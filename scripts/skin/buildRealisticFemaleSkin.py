"""
Build photorealistic, anatomically conformed MakeHuman/MPFB2 CC0 female skin
and portrait details (open 3D eyes, sculpted 3D eyebrows/eyelashes, updo hair)
in the exact shared Z-Anatomy millimeter atlas coordinate frame.

Inputs:  .cache/mh-female/{mpfb,mh,extracted,refs}
Outputs: .cache/mh-female/out/{skin_*,portrait_*,meta.json,textures/*}
"""
import gzip
import json
import math
import os
import re
import struct
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

BASE = Path('.cache/mh-female')
OUT = BASE / 'out'
TEX_OUT = OUT / 'textures'
OUT.mkdir(parents=True, exist_ok=True)
TEX_OUT.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# OBJ / target / mhclo helpers
# ---------------------------------------------------------------------------
def load_obj(path, keep_group=None):
    vs, vts, faces, face_vts, groups = [], [], [], [], {}
    cur = 'default'
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            if line.startswith('v '):
                vs.append(list(map(float, line.split()[1:4])))
            elif line.startswith('vt '):
                vts.append(list(map(float, line.split()[1:3])))
            elif line.startswith('g '):
                parts = line.split()
                if len(parts) > 1:
                    cur = parts[1]
            elif line.startswith('f '):
                toks = line.split()[1:]
                fv = [int(t.split('/')[0]) - 1 for t in toks]
                ft = [int(t.split('/')[1]) - 1 if '/' in t and t.split('/')[1] else -1 for t in toks]
                groups.setdefault(cur, []).append(len(faces))
                faces.append(fv)
                face_vts.append(ft)
    V = np.array(vs, dtype=np.float64)
    VT = np.array(vts, dtype=np.float64) if vts else np.zeros((0, 2), dtype=np.float64)
    if keep_group is not None:
        idxs = groups[keep_group]
        faces = [faces[i] for i in idxs]
        face_vts = [face_vts[i] for i in idxs]
    return V, VT, faces, face_vts, groups


def load_target_gz(path, V):
    V = V.copy()
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            p = line.split()
            V[int(p[0])] += [float(p[1]), float(p[2]), float(p[3])]
    return V


def fit_mhclo(mhclo_path, base_verts):
    """Fit a MakeHuman accessory (.mhclo + .obj) onto posed/conformed base_verts."""
    verts_map = []
    scale_x = scale_y = scale_z = None
    in_verts = False
    obj_file = None
    with open(mhclo_path, 'r', encoding='utf-8', errors='ignore') as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith('#'):
                continue
            if line.startswith('obj_file '):
                obj_file = line.split(None, 1)[1].strip()
                continue
            if line.startswith('x_scale '):
                p = line.split()
                scale_x = (int(p[1]), int(p[2]), float(p[3]))
                continue
            if line.startswith('y_scale '):
                p = line.split()
                scale_y = (int(p[1]), int(p[2]), float(p[3]))
                continue
            if line.startswith('z_scale '):
                p = line.split()
                scale_z = (int(p[1]), int(p[2]), float(p[3]))
                continue
            if line == 'verts 0':
                in_verts = True
                continue
            if line == 'delete_verts':
                in_verts = False
                continue
            if in_verts:
                p = line.split()
                if len(p) == 1:
                    verts_map.append(('single', int(p[0])))
                elif len(p) == 9:
                    verts_map.append(('bary', int(p[0]), int(p[1]), int(p[2]),
                                      float(p[3]), float(p[4]), float(p[5]),
                                      float(p[6]), float(p[7]), float(p[8])))
    sx = abs(base_verts[scale_x[1], 0] - base_verts[scale_x[0], 0]) / max(scale_x[2], 1e-6) if scale_x else 1.0
    sy = abs(base_verts[scale_y[1], 1] - base_verts[scale_y[0], 1]) / max(scale_y[2], 1e-6) if scale_y else 1.0
    sz = abs(base_verts[scale_z[1], 2] - base_verts[scale_z[0], 2]) / max(scale_z[2], 1e-6) if scale_z else 1.0
    out = np.zeros((len(verts_map), 3), dtype=np.float64)
    for idx, rec in enumerate(verts_map):
        if rec[0] == 'single':
            out[idx] = base_verts[rec[1]]
        else:
            _, v0, v1, v2, w0, w1, w2, ox, oy, oz = rec
            p = w0 * base_verts[v0] + w1 * base_verts[v1] + w2 * base_verts[v2]
            out[idx] = p + np.array([ox * sx, oy * sy, oz * sz])
    obj_path = Path(mhclo_path).parent / obj_file
    _, VT, faces, face_vts, _ = load_obj(obj_path)
    return out, VT, faces, face_vts


# ---------------------------------------------------------------------------
# Rotation & LBS posing
# ---------------------------------------------------------------------------
def rot_matrix(axis, angle):
    axis = np.asarray(axis, dtype=np.float64)
    n = np.linalg.norm(axis)
    if n < 1e-10 or abs(angle) < 1e-10:
        return np.eye(3)
    axis = axis / n
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + math.sin(angle) * K + (1.0 - math.cos(angle)) * (K @ K)


def rot_align(v_from, v_to):
    a = np.asarray(v_from, dtype=np.float64)
    b = np.asarray(v_to, dtype=np.float64)
    a = a / max(np.linalg.norm(a), 1e-10)
    b = b / max(np.linalg.norm(b), 1e-10)
    dot = float(np.clip(np.dot(a, b), -1.0, 1.0))
    if dot > 0.999999:
        return np.eye(3)
    if dot < -0.999999:
        ortho = np.array([1.0, 0.0, 0.0]) if abs(a[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
        return rot_matrix(np.cross(a, ortho), math.pi)
    axis = np.cross(a, b)
    angle = math.acos(dot)
    return rot_matrix(axis, angle)


def make_mat4(R, t):
    M = np.eye(4)
    M[:3, :3] = R
    M[:3, 3] = t
    return M


def mat4_about(pivot, R):
    p = np.asarray(pivot, dtype=np.float64)
    return make_mat4(R, p - R @ p)


def build_bone_weights(weights_json, n_verts):
    raw = weights_json['weights']
    bone_map = {}
    for bname, pairs in raw.items():
        idxs = np.array([p[0] for p in pairs], dtype=np.int32)
        ws = np.array([p[1] for p in pairs], dtype=np.float64)
        valid = (idxs >= 0) & (idxs < n_verts)
        bone_map[bname] = (idxs[valid], ws[valid])
    return bone_map


def apply_lbs_transform_group(V, weight_map, bone_names, M4):
    """Apply a single rigid transform M4 weighted over the union of bone_names."""
    wsum = np.zeros(len(V), dtype=np.float64)
    for b in bone_names:
        if b in weight_map:
            idxs, ws = weight_map[b]
            wsum[idxs] += ws
    wsum = np.clip(wsum, 0.0, 1.0)
    mask = wsum > 1e-6
    pts = V[mask]
    R, t = M4[:3, :3], M4[:3, 3]
    transformed = pts @ R.T + t
    out = V.copy()
    out[mask] = pts + wsum[mask, None] * (transformed - pts)
    return out


# ---------------------------------------------------------------------------
# Mesh packing / Catmull-Clark / normals / AO
# ---------------------------------------------------------------------------
def build_subdivided_quad_mesh(V, VT, faces, face_vts):
    """1x Catmull-Clark subdivision preserving exact UV seam splits!"""
    # Collect unique (v_idx, vt_idx) corners for UV-safe subdivision
    used_v = sorted(set(v for f in faces for v in f))
    v_remap = {v: i for i, v in enumerate(used_v)}
    P = V[used_v].copy()
    n_p = len(P)

    # Remap quad faces to local vertex indices
    F = [[v_remap[v] for v in f] for f in faces]

    # Collect unique UV coordinates actually referenced
    F_uv = face_vts
    n_f = len(F)

    # Face points (3D and UV)
    face_pts = np.zeros((n_f, 3), dtype=np.float64)
    face_uvs = np.zeros((n_f, 2), dtype=np.float64)
    for fi, (fq, fuv) in enumerate(zip(F, F_uv)):
        face_pts[fi] = P[fq].mean(0)
        face_uvs[fi] = VT[fuv].mean(0)

    # Edges in 3D topology & UV topology separately (prevents seam tearing!)
    edge_faces = {}
    edge_uv_mid = {}
    vert_edges = [[] for _ in range(n_p)]
    vert_faces = [[] for _ in range(n_p)]

    for fi, (fq, fuv) in enumerate(zip(F, F_uv)):
        k = len(fq)
        for j in range(k):
            v0, v1 = fq[j], fq[(j + 1) % k]
            key = (v0, v1) if v0 < v1 else (v1, v0)
            edge_faces.setdefault(key, []).append(fi)
            vert_faces[v0].append(fi)
            uv0, uv1 = fuv[j], fuv[(j + 1) % k]
            uvkey = (uv0, uv1) if uv0 < uv1 else (uv1, uv0)
            if uvkey not in edge_uv_mid:
                edge_uv_mid[uvkey] = 0.5 * (VT[uv0] + VT[uv1])

    edge_keys = list(edge_faces.keys())
    edge_id = {k: i for i, k in enumerate(edge_keys)}
    for ei, (v0, v1) in enumerate(edge_keys):
        vert_edges[v0].append(ei)
        vert_edges[v1].append(ei)

    n_e = len(edge_keys)
    edge_pts = np.zeros((n_e, 3), dtype=np.float64)
    for ei, (v0, v1) in enumerate(edge_keys):
        adj = edge_faces[(v0, v1)]
        if len(adj) == 2:
            edge_pts[ei] = 0.25 * (P[v0] + P[v1] + face_pts[adj[0]] + face_pts[adj[1]])
        else:
            edge_pts[ei] = 0.5 * (P[v0] + P[v1])

    # Updated original vertex positions (Catmull-Clark rule)
    P_new = np.zeros_like(P)
    for vi in range(n_p):
        adj_f = vert_faces[vi]
        adj_e = vert_edges[vi]
        n = len(adj_f)
        if len(adj_e) != n or n < 3:
            # Boundary (eye socket rim / mouth interior / etc.) -> keep smooth boundary crease
            bnd_nb = []
            for ei in adj_e:
                v0, v1 = edge_keys[ei]
                if len(edge_faces[(v0, v1)]) < 2:
                    bnd_nb.append(v1 if v0 == vi else v0)
            if len(bnd_nb) >= 2:
                P_new[vi] = 0.75 * P[vi] + 0.125 * (P[bnd_nb[0]] + P[bnd_nb[1]])
            else:
                P_new[vi] = P[vi]
        else:
            F_avg = face_pts[adj_f].mean(0)
            R_avg = np.mean([0.5 * (P[edge_keys[ei][0]] + P[edge_keys[ei][1]]) for ei in adj_e], axis=0)
            P_new[vi] = (F_avg + 2.0 * R_avg + (n - 3.0) * P[vi]) / n

    # Combine welded 3D positions: [orig verts, edge verts, face verts]
    V_sub = np.vstack([P_new, edge_pts, face_pts])
    uv_edge_keys = list(edge_uv_mid.keys())
    uv_edge_id = {k: i for i, k in enumerate(uv_edge_keys)}
    n_vt = len(VT)
    n_uve = len(uv_edge_keys)
    UV_sub = np.vstack([
        VT,
        np.array([edge_uv_mid[k] for k in uv_edge_keys], dtype=np.float64),
        face_uvs,
    ])

    tris_v = []
    tris_uv = []
    for fi, (fq, fuv) in enumerate(zip(F, F_uv)):
        k = len(fq)
        fp_i = n_p + n_e + fi
        fuv_i = n_vt + n_uve + fi
        for j in range(k):
            v_prev = fq[(j - 1) % k]
            v_curr = fq[j]
            v_next = fq[(j + 1) % k]
            ek_prev = (v_prev, v_curr) if v_prev < v_curr else (v_curr, v_prev)
            ek_next = (v_curr, v_next) if v_curr < v_next else (v_next, v_curr)
            ep_prev = n_p + edge_id[ek_prev]
            ep_next = n_p + edge_id[ek_next]

            u_prev = fuv[(j - 1) % k]
            u_curr = fuv[j]
            u_next = fuv[(j + 1) % k]
            uk_prev = (u_prev, u_curr) if u_prev < u_curr else (u_curr, u_prev)
            uk_next = (u_curr, u_next) if u_curr < u_next else (u_next, u_curr)
            up_prev = n_vt + uv_edge_id[uk_prev]
            up_next = n_vt + uv_edge_id[uk_next]

            # Split child quad (v_curr, ep_next, fp_i, ep_prev) into 2 CCW triangles
            tris_v.append([v_curr, ep_next, fp_i])
            tris_uv.append([u_curr, up_next, fuv_i])
            tris_v.append([v_curr, fp_i, ep_prev])
            tris_uv.append([u_curr, fuv_i, up_prev])

    return V_sub, UV_sub, np.array(tris_v, dtype=np.int32), np.array(tris_uv, dtype=np.int32), used_v


def vertex_normals(P, T):
    N = np.zeros_like(P, dtype=np.float64)
    p0, p1, p2 = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    for j in range(3):
        np.add.at(N, T[:, j], fn)
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    return N / np.maximum(ln, 1e-10)


def read_packed(prefix):
    meta = json.loads((BASE / 'refs' / f'{prefix}.json').read_text())
    buf = (BASE / 'refs' / f'{prefix}.bin').read_bytes()
    out = []
    off = 0
    for m in meta:
        vc, ic = m['vertCount'], m['idxCount']
        pos = np.frombuffer(buf, dtype=np.float32, count=vc * 3, offset=off).reshape(-1, 3).astype(np.float64)
        off += vc * 12
        idx = np.frombuffer(buf, dtype=np.uint32, count=ic, offset=off).reshape(-1, 3).astype(np.int32)
        off += ic * 4
        out.append((m['name'], pos, idx))
    return out


# ---------------------------------------------------------------------------
# Smooth PBR texture synthesis (2048x2048)
# ---------------------------------------------------------------------------
def build_skin_textures(base_V_final, base_UV, base_T_v, base_T_uv, breast_marks):
    print('[TEX] Synthesizing 2048x2048 PBR female skin maps...')
    ex = BASE / 'extracted' / 'skins01_cc0' / 'skins'
    # Primary photographic female skin (CC0)
    albedo_main = np.array(Image.open(ex / 'onlytheghosts_young_eurasian_female' / 'young_eurasian_female_diffuse.png').convert('RGB'), dtype=np.float32) / 255.0
    # Clean hairless scalp & tone reference (CC0)
    albedo_clean = np.array(Image.open(ex / 'bobby_03_young_female_hairless' / 'Young_Female_Hairless.png').convert('RGB'), dtype=np.float32) / 255.0
    H, W = albedo_main.shape[:2]

    def load_mask(fn):
        m = np.array(Image.open(BASE / 'mpfb' / 'textures' / fn).convert('L').resize((W, H), Image.BILINEAR), dtype=np.float32) / 255.0
        return m

    m_face = load_mask('mpfb_face.jpg')
    m_lips = load_mask('mpfb_lips.jpg')
    m_areola = load_mask('mpfb_aureolae.jpg')
    m_eyelids = load_mask('mpfb_eyelids.jpg')
    m_ears = load_mask('mpfb_ears.jpg')
    m_fnails = load_mask('mpfb_fingernails.jpg')
    m_tnails = load_mask('mpfb_toenails.jpg')

    # Softly remove shaved stubble on scalp using clean skin tone from bobby_03
    # Push blend boundary up past the hairline so the forehead stays 100% uniform!
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32) / H
    head_fan = np.clip((xx - 0.67) / 0.05, 0, 1) * np.clip(1.0 - (yy - 0.86) / 0.04, 0, 1)
    face_skin = (m_face > 0.5) & (m_lips < 0.1) & (m_eyelids < 0.2)
    mean_main = albedo_main[face_skin].mean(0)
    mean_clean = albedo_clean[face_skin].mean(0)
    clean_matched = np.clip(albedo_clean * (mean_main / np.maximum(mean_clean, 1e-4)), 0, 1)
    scalp_mask = head_fan * (1.0 - np.clip(m_face * 1.8, 0, 1)) * (1.0 - np.clip(m_ears * 1.6, 0, 1))
    scalp_mask = ndi.gaussian_filter(np.clip(scalp_mask, 0, 1), 10.0)
    albedo = albedo_main * (1.0 - scalp_mask[..., None] * 0.85) + clean_matched * (scalp_mask[..., None] * 0.85)

    # Also erase the small "©MakeHuman.org" watermark in the bottom-right unused margin corner
    # by filling with the clean border skin color (CC0 allows modification; keeps atlas clean)
    corner_color = np.median(albedo[int(0.02 * H):int(0.08 * H), int(0.92 * W):int(0.98 * W)].reshape(-1, 3), axis=0)
    albedo[int(0.84 * H):, int(0.95 * W):] = corner_color

    # Fresh warm-ivory rose sculptural skin calibration
    albedo = np.clip(albedo ** 1.02, 0, 1)
    albedo[..., 0] = np.clip(albedo[..., 0] * 1.00, 0, 1)
    albedo[..., 1] = np.clip(albedo[..., 1] * 0.945, 0, 1)
    albedo[..., 2] = np.clip(albedo[..., 2] * 0.915, 0, 1)

    # Subtle natural healthy lip blush (soft rosy terracotta)
    lip_soft = ndi.gaussian_filter(np.clip(m_lips, 0, 1), 2.5)[..., None]
    lip_tone = np.array([0.72, 0.37, 0.37], dtype=np.float32)
    albedo = albedo * (1.0 - 0.24 * lip_soft) + lip_tone * (0.24 * lip_soft)

    # Subtle natural warmth on cheekbones
    albedo_u8 = np.uint8(np.clip(np.rint(albedo * 255.0), 0, 255))
    Image.fromarray(albedo_u8, 'RGB').save(TEX_OUT / 'skin_albedo.jpg', quality=92, optimize=True)

    # --- Silky Micro-pore Normal Map (OpenGL +Y tangent space, 1024x1024) ---
    NW, NH = 1024, 1024
    rng = np.random.default_rng(42)
    alb_s = cv2.resize(albedo, (NW, NH), interpolation=cv2.INTER_AREA)
    m_face_s = cv2.resize(m_face, (NW, NH), interpolation=cv2.INTER_LINEAR)
    m_lips_s = cv2.resize(m_lips, (NW, NH), interpolation=cv2.INTER_LINEAR)
    m_ears_s = cv2.resize(m_ears, (NW, NH), interpolation=cv2.INTER_LINEAR)
    m_area_s = cv2.resize(m_areola, (NW, NH), interpolation=cv2.INTER_LINEAR)
    m_elid_s = cv2.resize(m_eyelids, (NW, NH), interpolation=cv2.INTER_LINEAR)
    nail_s = cv2.resize(np.clip(m_fnails + m_tnails, 0, 1), (NW, NH), interpolation=cv2.INTER_LINEAR)

    lum = (0.299 * alb_s[..., 0] + 0.587 * alb_s[..., 1] + 0.114 * alb_s[..., 2]).astype(np.float32)
    hp = lum - cv2.GaussianBlur(lum, (0, 0), 2.0)
    hp = np.clip(hp * 1.4, -0.18, 0.18)

    n_fine = rng.standard_normal((NH, NW)).astype(np.float32)
    pores_fine = cv2.GaussianBlur(n_fine, (0, 0), 0.75) - cv2.GaussianBlur(n_fine, (0, 0), 1.8)
    pores_fine /= max(pores_fine.std(), 1e-4)
    pores_fine = np.clip(pores_fine, -2.0, 2.0) * 0.22

    lip_lines = cv2.GaussianBlur(rng.standard_normal((NH // 2, NW)).astype(np.float32), (0, 0), 0.6)
    lip_lines = cv2.resize(lip_lines, (NW, NH), interpolation=cv2.INTER_LINEAR)
    lip_lines = cv2.Sobel(lip_lines, cv2.CV_32F, 1, 0, ksize=3) * 0.08

    # Delicate, silky velvet skin relief — ZERO golf-ball orange-peel bumps!
    height = (
        hp * 0.35
        + pores_fine * (0.14 + 0.16 * m_face_s) * (1.0 - 0.90 * nail_s) * (1.0 - 0.65 * m_lips_s)
        + lip_lines * m_lips_s * 0.30
    )
    height = cv2.GaussianBlur(height.astype(np.float32), (0, 0), 0.6)
    gx = cv2.Sobel(height, cv2.CV_32F, 1, 0, ksize=3) * 0.10
    gy = cv2.Sobel(height, cv2.CV_32F, 0, 1, ksize=3) * 0.10
    nx = -gx
    ny = gy  # OpenGL +Y tangent-space convention for glTF
    nz = np.ones_like(nx)
    nlen = np.sqrt(nx * nx + ny * ny + nz * nz)
    nrgb = np.stack([(nx / nlen) * 0.5 + 0.5, (ny / nlen) * 0.5 + 0.5, (nz / nlen) * 0.5 + 0.5], axis=-1)
    normal_u8 = np.uint8(np.clip(np.rint(nrgb * 255.0), 0, 255))
    Image.fromarray(normal_u8, 'RGB').save(TEX_OUT / 'skin_normal.png', optimize=True)

    # --- Anatomical Roughness Map (glTF metallicRoughnessTexture: G=roughness, B=metalness=0) ---
    rough = np.full((NH, NW), 0.51, dtype=np.float32)  # luminous satin sculptural body skin
    rough = rough * (1.0 - 0.85 * m_face_s) + 0.45 * (0.85 * m_face_s)  # refined face sheen
    rough = rough * (1.0 - 0.7 * m_ears_s) + 0.48 * (0.7 * m_ears_s)
    rough = rough * (1.0 - 0.7 * m_elid_s) + 0.44 * (0.7 * m_elid_s)
    rough = rough * (1.0 - 0.7 * m_area_s) + 0.49 * (0.7 * m_area_s)
    rough = rough * (1.0 - 0.9 * m_lips_s) + 0.34 * (0.9 * m_lips_s)  # hydrated lips
    rough = rough * (1.0 - 0.95 * nail_s) + 0.24 * (0.95 * nail_s)  # glossy keratin nails
    rough += pores_fine * 0.03 * (1.0 - 0.8 * nail_s)
    rough = np.clip(rough, 0.20, 0.82)
    mr = np.zeros((NH, NW, 3), dtype=np.uint8)
    mr[..., 1] = np.uint8(np.rint(rough * 255.0))
    Image.fromarray(mr, 'RGB').save(TEX_OUT / 'skin_mr.png', optimize=True)
    print(f'  Saved skin_albedo.jpg ({(TEX_OUT/"skin_albedo.jpg").stat().st_size/1024:.0f} KB), '
          f'skin_normal.png ({(TEX_OUT/"skin_normal.png").stat().st_size/1024:.0f} KB), '
          f'skin_mr.png ({(TEX_OUT/"skin_mr.png").stat().st_size/1024:.0f} KB)')


def build_portrait_textures():
    print('[TEX] Preparing eye & hair PBR textures...')
    # Natural rich dark hazel-brown eyes (zero reddish/ruby cast!)
    eye = np.array(Image.open(BASE / 'mh' / 'eyes' / 'materials' / 'brown_eye.png').convert('RGB'), dtype=np.float32) / 255.0
    eye_lum = eye.mean(2)
    # Detect saturated warm iris fibers vs neutral sclera/pupil
    iris_zone = (eye_lum > 0.04) & (eye_lum < 0.56) & ((eye[..., 0] - eye[..., 2]) > 0.04)
    # Convert iris smoothly to rich natural espresso/hazel-brown (reduce excess red!)
    r, g, b = eye[..., 0], eye[..., 1], eye[..., 2]
    eye_out = eye.copy()
    eye_out[..., 0] = np.where(iris_zone, np.clip(r * 0.68 + 0.03, 0, 1), np.clip(r * 0.96, 0, 1))
    eye_out[..., 1] = np.where(iris_zone, np.clip(g * 1.05 + 0.04, 0, 1), np.clip(g * 0.96, 0, 1))
    eye_out[..., 2] = np.where(iris_zone, np.clip(b * 1.25 + 0.04, 0, 1), np.clip(b * 0.97, 0, 1))
    # Gentle overall sclera & iris clarity lift
    eye_out = np.clip(eye_out ** 0.92, 0, 1)
    Image.fromarray(np.uint8(np.rint(eye_out * 255)), 'RGB').resize((1024, 1024), Image.LANCZOS).save(
        TEX_OUT / 'eye_albedo.jpg', quality=92, optimize=True
    )

    # Clean & color-grade elvs_50s_updo hair texture (rich natural dark chestnut brunette)
    updo_dir = BASE / 'extracted' / 'hair02_ccby' / 'hair' / 'elvs_50s_updo'
    col = cv2.imread(str(updo_dir / 'patsytex1.png'), cv2.IMREAD_UNCHANGED)  # BGRA
    nrm = cv2.imread(str(updo_dir / 'normals.png'), cv2.IMREAD_UNCHANGED)  # BGRA
    rgb = cv2.cvtColor(col[:, :, :3], cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    alpha = col[:, :, 3].astype(np.float32) / 255.0
    # Zero out detached messy wispy blobs in upper-left corner of patsytex1.png
    # (keeps clean main hair sheets intact and eliminates jagged clumps behind ear!)
    alpha[:int(0.46 * alpha.shape[0]), :int(0.38 * alpha.shape[1])] = 0.0
    # Deepen slightly to elegant dark warm chestnut so it frames the face naturally
    rgb = np.clip((rgb ** 1.25) * np.array([0.72, 0.62, 0.56], dtype=np.float32), 0, 1)
    # Premultiply color clean into transparent pixels to avoid white halo fringes
    opaque = alpha > 0.08
    if np.any(opaque):
        mean_col = np.median(rgb[opaque], axis=0)
        rgb[~opaque] = mean_col
    rgba = np.dstack([np.uint8(np.rint(rgb * 255)), np.uint8(np.rint(alpha * 255))])
    Image.fromarray(rgba, 'RGBA').save(TEX_OUT / 'hair_albedo.png', optimize=True)

    # Hair tangent normal map (strip alpha, fix OpenCV iCCP issue)
    nrgb = cv2.cvtColor(nrm[:, :, :3], cv2.COLOR_BGR2RGB)
    Image.fromarray(nrgb, 'RGB').save(TEX_OUT / 'hair_normal.png', optimize=True)
    print(f'  Saved eye_albedo.jpg, hair_albedo.png ({(TEX_OUT/"hair_albedo.png").stat().st_size/1024:.0f} KB), hair_normal.png')


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------
def main():
    print('=== Step 1: Load MakeHuman base.obj + female young morph target ===')
    V0, VT, body_faces, body_fuvs, groups = load_obj(BASE / 'mpfb/3dobjs/base.obj', keep_group='body')
    _, _, _, _, all_groups = load_obj(BASE / 'mpfb/3dobjs/base.obj')
    # Collect joint centroids from original vertex indices inside base.obj
    raw_V, _, raw_faces, _, raw_groups = load_obj(BASE / 'mpfb/3dobjs/base.obj')
    V_mh = load_target_gz(BASE / 'mpfb/targets/caucasian-female-young.target.gz', raw_V)

    def jc(name):
        fis = raw_groups[name]
        vs = sorted(set(v for fi in fis for v in raw_faces[fi]))
        return V_mh[vs].mean(0) * 100.0  # decimeters -> millimetres

    # Scale MakeHuman into mm right away for crystal-clear geometry math
    V = V_mh * 100.0
    weights_json = json.loads((BASE / 'mpfb/rigs/weights.default.json').read_text())
    wmap = build_bone_weights(weights_json, len(V))

    print('=== Step 2: LBS pose MakeHuman A-pose -> Z-Anatomy standing pose ===')
    lm = json.loads((BASE / 'refs/landmarks.json').read_text())
    internal = read_packed('internal_all')
    internal_dict = {n: p for n, p, _ in internal}
    digit_words = {1: 'first', 2: 'second', 3: 'third', 4: 'fourth', 5: 'fifth'}

    def target_dir(name_a, name_b):
        return np.array(lm[name_b]['centroid']) - np.array(lm[name_a]['centroid'])

    # Approximate Z-Anatomy elbow / wrist positions from bone bboxes
    def bone_end(name, which='min_y'):
        d = lm[name]
        if which == 'min_y':
            return np.array([d['centroid'][0], d['min'][1], d['centroid'][2]])
        if which == 'max_y':
            return np.array([d['centroid'][0], d['max'][1], d['centroid'][2]])
        return np.array(d['centroid'])

    # Uniform scale estimate from eye-to-ankle height
    mh_eye_y = 0.5 * (jc('joint-l-eye')[1] + jc('joint-r-eye')[1])
    mh_ankle_y = 0.5 * (jc('joint-l-ankle')[1] + jc('joint-r-ankle')[1])
    za_eye_y = 0.5 * (lm['Sclera_Left']['centroid'][1] + lm['Sclera_Right']['centroid'][1])
    za_ankle_y = 0.5 * (lm['Talus_Left']['centroid'][1] + lm['Talus_Right']['centroid'][1])
    s_global = (za_eye_y - za_ankle_y) / (mh_eye_y - mh_ankle_y)
    print(f'  Global scale (eye-ankle match): {s_global:.4f}')

    # Pre-scale V to mm matching Z-Anatomy stature
    V = V * s_global
    # Helper to query current joint center after transforms
    def jnow(name):
        fis = raw_groups[name]
        vs = sorted(set(v for fi in fis for v in raw_faces[fi]))
        return V[vs].mean(0)

    # First translate so eye midpoint matches Z-Anatomy Sclera midpoint
    mh_eye_mid = 0.5 * (jnow('joint-l-eye') + jnow('joint-r-eye'))
    za_eye_mid = 0.5 * (np.array(lm['Sclera_Left']['centroid']) + np.array(lm['Sclera_Right']['centroid']))
    V += (za_eye_mid - mh_eye_mid)
    # Slight Z shift so MH corneal rim sits flush in front of Z-Anatomy cornea (maxZ=80.21)
    print('  After eye align, MH ankle Y:', round(float(jnow('joint-l-ankle')[1]), 1), 'ZA talus Y:', round(float(za_ankle_y), 1))

    # Helper to apply rigid transform to a joint point as well as skin vertices
    def xform_pt(M4, pt):
        return M4[:3, :3] @ np.asarray(pt, dtype=np.float64) + M4[:3, 3]

    # Pose arms: rotate upper arm -> align with Z-Anatomy humerus direction,
    # then rotate lower arm -> align with Z-Anatomy forearm + supinate palm forward (+Z).
    for side, sgn, b_suf in [('Left', 1.0, 'L'), ('Right', -1.0, 'R')]:
        sh = jnow(f'joint-{b_suf.lower()}-shoulder')
        el = jnow(f'joint-{b_suf.lower()}-elbow')
        ha = jnow(f'joint-{b_suf.lower()}-hand')

        # Z-Anatomy shoulder -> elbow -> wrist approx (centered on humerus/ulna/radius centerline)
        za_sh = np.array([sgn * 176.0, 1408.0, -45.0])
        za_el = np.array([sgn * 235.0, 1126.0, -40.0])
        za_wr = np.array([sgn * 276.0, 886.0, 2.0])

        R_ua = rot_align(el - sh, za_el - za_sh)
        M_ua = mat4_about(sh, R_ua)
        ua_bones = [k for k in wmap if (k.endswith(f'.{b_suf}') and any(p in k for p in ['upperarm', 'lowerarm', 'wrist', 'metacarpal', 'finger']))]
        V = apply_lbs_transform_group(V, wmap, ua_bones, M_ua)
        el2 = xform_pt(M_ua, el)
        ha2 = xform_pt(M_ua, ha)

        R_la = rot_align(ha2 - el2, za_wr - za_el)
        M_la = mat4_about(el2, R_la)
        la_bones = [k for k in wmap if (k.endswith(f'.{b_suf}') and any(p in k for p in ['lowerarm', 'wrist', 'metacarpal', 'finger']))]
        V = apply_lbs_transform_group(V, wmap, la_bones, M_la)
        el3 = el2
        ha3 = xform_pt(M_la, ha2)

        # Supinate palm gently to face anteriorly (+Z), matching Z-Anatomy anatomical position
        f1 = V[wmap[f'finger1-2.{b_suf}'][0]].mean(0) if f'finger1-2.{b_suf}' in wmap else ha3
        f5 = V[wmap[f'finger5-2.{b_suf}'][0]].mean(0) if f'finger5-2.{b_suf}' in wmap else ha3
        forearm_axis = (ha3 - el3) / max(np.linalg.norm(ha3 - el3), 1e-6)
        cur_lat = f1 - f5
        cur_lat_p = cur_lat - forearm_axis * np.dot(cur_lat, forearm_axis)
        want_lat = np.array([sgn, 0.0, 0.0])
        want_lat_p = want_lat - forearm_axis * np.dot(want_lat, forearm_axis)
        if np.linalg.norm(cur_lat_p) > 1e-4 and np.linalg.norm(want_lat_p) > 1e-4:
            cur_lat_p /= np.linalg.norm(cur_lat_p)
            want_lat_p /= np.linalg.norm(want_lat_p)
            ang = math.acos(float(np.clip(np.dot(cur_lat_p, want_lat_p), -1.0, 1.0)))
            cross_sign = 1.0 if np.dot(np.cross(cur_lat_p, want_lat_p), forearm_axis) >= 0 else -1.0
            total_ang = cross_sign * ang
            print(f'  Supinating {side} forearm by {math.degrees(total_ang):.1f} deg')
            R_sup1 = rot_matrix(forearm_axis, total_ang * 0.55)
            R_sup2 = rot_matrix(forearm_axis, total_ang * 0.45)
            hand_bones = [k for k in wmap if k.endswith(f'.{b_suf}') and any(p in k for p in ['wrist', 'metacarpal', 'finger'])]
            V = apply_lbs_transform_group(V, wmap, [f'lowerarm02.{b_suf}'] + hand_bones, mat4_about(el3, R_sup1))
            V = apply_lbs_transform_group(V, wmap, hand_bones, mat4_about(ha3, R_sup2))

        # Smooth radial forearm & elbow wrap (1.075x around elbow->wrist centerline) + -4.5mm Z alignment
        fa_bones = [k for k in wmap if k.endswith(f'.{b_suf}') and any(p in k for p in ['lowerarm'])]
        fa_w = np.zeros(len(V), dtype=np.float64)
        for fb in fa_bones:
            idxs, ws = wmap[fb]
            fa_w[idxs] += ws
        fa_w = np.clip(fa_w, 0.0, 1.0)
        seg = ha3 - el3
        seg_len2 = max(float(np.dot(seg, seg)), 1e-6)
        t_seg = np.clip((V - el3) @ seg / seg_len2, 0.0, 1.0)
        closest = el3 + t_seg[:, None] * seg
        V = V + fa_w[:, None] * (0.075 * (V - closest) + np.array([0.0, 0.0, -4.5]))

        # Gently extend wrist backward (-5 deg around X) so both dorsal and palmar wrist align cleanly
        R_wr_ext = rot_matrix(np.array([1.0, 0.0, 0.0]), math.radians(-5.0))
        V = apply_lbs_transform_group(V, wmap, hand_bones, mat4_about(ha3, R_wr_ext))

        # Pose legs slightly closer together to match Z-Anatomy hip -> knee -> ankle stance
        hip = jnow(f'joint-{b_suf.lower()}-upper-leg')
        kn = jnow(f'joint-{b_suf.lower()}-knee')
        an = jnow(f'joint-{b_suf.lower()}-ankle')
        za_hip = np.array([sgn * 90.0, 882.0, -16.0])
        za_kn = np.array([sgn * 80.0, 460.0, -24.0])
        za_an = np.array(lm[f'Talus_{side}']['centroid'])
        R_ul = rot_align(kn - hip, za_kn - za_hip)
        M_ul = mat4_about(hip, R_ul)
        ul_bones = [k for k in wmap if k.endswith(f'.{b_suf}') and any(p in k for p in ['upperleg', 'lowerleg', 'foot', 'toe'])]
        V = apply_lbs_transform_group(V, wmap, ul_bones, M_ul)
        kn2 = xform_pt(M_ul, kn)
        an2 = xform_pt(M_ul, an)

        R_ll = rot_align(an2 - kn2, za_an - za_kn)
        M_ll = mat4_about(kn2, R_ll)
        ll_bones = [k for k in wmap if k.endswith(f'.{b_suf}') and any(p in k for p in ['lowerleg', 'foot', 'toe'])]
        V = apply_lbs_transform_group(V, wmap, ll_bones, M_ll)
        an3 = xform_pt(M_ll, an2)

        # Keep feet level on floor plane
        R_ft = rot_align(R_ll @ R_ul @ np.array([0.0, 1.0, 0.0]), np.array([0.0, 1.0, 0.0]))
        ft_bones = [k for k in wmap if k.endswith(f'.{b_suf}') and any(p in k for p in ['foot', 'toe'])]
        V = apply_lbs_transform_group(V, wmap, ft_bones, mat4_about(an3, R_ft))

        # Precompute body vertex mask so bone bbox fits NEVER touch helper/far vertices
        body_v_arr = np.array(sorted(set(v for f in body_faces for v in f)), dtype=np.int32)
        body_v_mask = np.zeros(len(V), dtype=bool)
        body_v_mask[body_v_arr] = True

        # Match hand & finger skeleton smoothly with ISOTROPIC scaling + dorsal/palmar thickness
        # (keeps all 5 fingers slender, graceful, untwisted, and completely enclosing dorsal fascia & bones!)
        if f'hand_skeleton_{side}' in lm:
            hd_bones = [k for k in wmap if k.endswith(f'.{b_suf}') and any(p in k for p in ['wrist', 'metacarpal', 'finger'])]
            hd_w = np.zeros(len(V), dtype=np.float64)
            for b in hd_bones:
                idxs, ws = wmap[b]
                hd_w[idxs] += ws
            hd_w = np.clip(hd_w, 0.0, 1.0)
            hd_core = np.flatnonzero(body_v_mask & (hd_w > 0.35))
            if len(hd_core) > 10:
                mh_min = V[hd_core].min(0); mh_max = V[hd_core].max(0)
                mh_c = 0.5 * (mh_min + mh_max); mh_sz = np.maximum(mh_max - mh_min, 1e-3)
                za_min = np.array(lm[f'hand_skeleton_{side}']['min']) - np.array([9.0, 10.0, 9.0])
                za_max = np.array(lm[f'hand_skeleton_{side}']['max']) + np.array([9.0, 10.0, 9.0])
                for fn in (f'Dorsal_fascia_of_hand_{side}', f'Palmar_aponeurosis_{side}'):
                    if fn in internal_dict:
                        fp = internal_dict[fn]
                        za_min = np.minimum(za_min, fp.min(0) - np.array([4.0, 4.0, 5.0]))
                        za_max = np.maximum(za_max, fp.max(0) + np.array([4.0, 4.0, 5.0]))
                za_c = 0.5 * (za_min + za_max); za_sz = za_max - za_min
                za_c[2] -= 5.0
                s_hd = float(np.clip(np.median(za_sz / mh_sz), 1.00, 1.15))
                target_hd = za_c + (V - mh_c) * s_hd
                target_hd[:, 2] = za_c[2] + (V[:, 2] - mh_c[2]) * (s_hd * 1.18)
                V = V + hd_w[:, None] * np.clip(target_hd - V, -55.0, 55.0)

        # Per-digit rigid bone-group translation + gentle radial padding (digits 1..5)
        for d in range(1, 6):
            word = digit_words[d]
            ph_names = [
                f'Proximal_phalanx_of_{word}_finger_of_hand_{side}',
                f'Middle_phalanx_of_{word}_finger_of_hand_{side}',
                f'Distal_phalanx_of_{word}_finger_of_hand_{side}',
            ]
            if d == 1:
                ph_names.append(f'First_metacarpal_bone_{side}')
            ph_pts = [internal_dict[n] for n in ph_names if n in internal_dict]
            if not ph_pts:
                continue
            za_ph = np.vstack(ph_pts)
            za_mid = 0.5 * (za_ph.min(0) + za_ph.max(0))
            dg_bones = [f'finger{d}-1.{b_suf}', f'finger{d}-2.{b_suf}', f'finger{d}-3.{b_suf}']
            if d == 1 and f'metacarpal1.{b_suf}' in wmap:
                dg_bones.append(f'metacarpal1.{b_suf}')
            dg_w = np.zeros(len(V), dtype=np.float64)
            for db in dg_bones:
                if db in wmap:
                    idxs, ws = wmap[db]
                    dg_w[idxs] += ws
            dg_w = np.clip(dg_w, 0.0, 1.0)
            dg_core = np.flatnonzero(body_v_mask & (dg_w > 0.35))
            if len(dg_core) > 4:
                # Align digit 2..5 proximal->distal axis conservatively onto Z-Anatomy phalanx axis
                p_name = f'Proximal_phalanx_of_{word}_finger_of_hand_{side}'
                d_name = f'Distal_phalanx_of_{word}_finger_of_hand_{side}'
                if d >= 2 and p_name in internal_dict and d_name in internal_dict and f'finger{d}-1.{b_suf}' in wmap and f'finger{d}-3.{b_suf}' in wmap:
                    mh_prox = V[wmap[f'finger{d}-1.{b_suf}'][0]].mean(0)
                    mh_dist = V[wmap[f'finger{d}-3.{b_suf}'][0]].mean(0)
                    za_prox = internal_dict[p_name].mean(0)
                    za_dist = internal_dict[d_name].mean(0)
                    v_from = mh_dist - mh_prox
                    v_to = za_dist - za_prox
                    if np.linalg.norm(v_from) > 1e-3 and np.linalg.norm(v_to) > 1e-3:
                        R_dg = rot_align(v_from, v_to)
                        V = apply_lbs_transform_group(V, wmap, dg_bones, mat4_about(mh_prox, R_dg))
                mh_d_pts = V[dg_core]
                mh_mid = 0.5 * (mh_d_pts.min(0) + mh_d_pts.max(0))
                shift = np.clip(za_mid - mh_mid, -36.0, 36.0)
                if d >= 2:
                    shift[2] -= 5.0
                if 2 <= d <= 3:
                    shift[2] -= 3.5
                elif d == 4:
                    shift[2] -= 1.5
                if d == 5:
                    shift[1] -= 3.0
                    shift[2] -= 2.0
                target_dg = mh_mid + shift + (V - mh_mid) * np.array([1.06, 1.04, 1.12])
                V = V + dg_w[:, None] * np.clip(target_dg - V, -42.0, 42.0)

        # Match foot & toe bounding box smoothly to Z-Anatomy foot skeleton
        if f'foot_skeleton_{side}' in lm:
            ft_w = np.zeros(len(V), dtype=np.float64)
            for b in ft_bones:
                idxs, ws = wmap[b]
                ft_w[idxs] += ws
            ft_w = np.clip(ft_w, 0.0, 1.0)
            ft_core = np.flatnonzero(body_v_mask & (ft_w > 0.35))
            if len(ft_core) > 10:
                mh_min = V[ft_core].min(0); mh_max = V[ft_core].max(0)
                mh_c = 0.5 * (mh_min + mh_max); mh_sz = np.maximum(mh_max - mh_min, 1e-3)
                za_min = np.array(lm[f'foot_skeleton_{side}']['min']) - np.array([8.0, 10.0, 12.0])
                za_max = np.array(lm[f'foot_skeleton_{side}']['max']) + np.array([8.0, 10.0, 14.0])
                za_c = 0.5 * (za_min + za_max); za_sz = za_max - za_min
                scale_ft = np.clip(za_sz / mh_sz, 0.92, 1.28)
                target_ft = za_c + (V - mh_c) * scale_ft
                V = V + ft_w[:, None] * np.clip(target_ft - V, -55.0, 55.0)

    # Re-align eye midpoint tightly to Z-Anatomy Sclera midpoint (keep head exact!)
    mh_eye_mid = 0.5 * (jnow('joint-l-eye') + jnow('joint-r-eye'))
    V += (za_eye_mid - mh_eye_mid)

    # Match Z-Anatomy sagittal (Z) curvature along spine/pelvis/knee/foot smoothly
    # (leaves the sculpted MakeHuman head & face 100% rigid and untouched!)
    y = V[:, 1]
    def smoothstep(edge0, edge1, x):
        t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)
    # 1. Gentle ANTERIOR sagittal alignment (leaves posterior back cleanly behind spine!)
    head_fade = 1.0 - smoothstep(1400.0, 1515.0, y)
    ant_mask = smoothstep(-25.0, 45.0, V[:, 2])
    torso_z_shift = head_fade * ant_mask * (
        18.0 * smoothstep(200.0, 480.0, y) * (1.0 - smoothstep(680.0, 960.0, y))
        + 18.0 * smoothstep(700.0, 900.0, y) * (1.0 - smoothstep(1150.0, 1380.0, y))
    )
    V[:, 2] += torso_z_shift
    # 2. Gentle anteroposterior & lateral body fullness matching Z-Anatomy's skeleton/ribs
    torso_mask = head_fade * smoothstep(90.0, 260.0, y)
    limb_mask = (np.abs(V[:, 0]) > 170.0) & (y < 1420.0)
    trunk_w = torso_mask * (~limb_mask)
    # Subtle, anatomically faithful back contour (fade posterior expansion lower to avoid C7/T1 bump!)
    back_fade = 1.0 - smoothstep(1270.0, 1400.0, y)
    back_trunk = trunk_w * smoothstep(10.0, -50.0, V[:, 2]) * back_fade
    V[:, 2] -= back_trunk * 5.0
    lumbar_back = (
        smoothstep(860.0, 930.0, y)
        * (1.0 - smoothstep(1180.0, 1255.0, y))
        * np.exp(-0.5 * (V[:, 0] / 80.0) ** 2)
        * smoothstep(-35.0, -80.0, V[:, 2])
    )
    V[:, 2] -= lumbar_back * 12.0
    # Smooth posterior neck / nape clearance starting above upper back (NO upper-back step/bump!)
    nape_w = (
        smoothstep(1485.0, 1530.0, y)
        * (1.0 - smoothstep(1605.0, 1635.0, y))
        * (np.abs(V[:, 0]) < 65.0)
        * smoothstep(-25.0, -55.0, V[:, 2])
    )
    V[:, 2] -= nape_w * 10.0
    # Smooth lateral-posterior ribcage flank wrap (buries Latissimus_dorsi & 6th/7th rib peeks!)
    flank_w = (
        smoothstep(1150.0, 1210.0, y)
        * (1.0 - smoothstep(1345.0, 1395.0, y))
        * smoothstep(85.0, 125.0, np.abs(V[:, 0]))
        * (np.abs(V[:, 0]) < 185.0)
        * smoothstep(25.0, -25.0, V[:, 2])
    )
    V[:, 0] += flank_w * np.sign(V[:, 0]) * 10.0
    V[:, 2] -= flank_w * 8.0
    V[:, 2] += trunk_w * np.where(V[:, 2] < 0.0, back_fade, 1.0) * (0.12 * V[:, 2])
    # Gentle smoothing tuck over residual C7/T1 upper-back prominence
    c7_tuck = (
        smoothstep(1355.0, 1405.0, y)
        * (1.0 - smoothstep(1435.0, 1480.0, y))
        * np.exp(-0.5 * (V[:, 0] / 75.0) ** 2)
        * smoothstep(-85.0, -125.0, V[:, 2])
    )
    V[:, 2] += c7_tuck * 10.0
    # 3. Gently thicken lower neck ONLY (keeps sculpted feminine jawline 100% sleek & slender!)
    neck_w = smoothstep(1380.0, 1440.0, y) * (1.0 - smoothstep(1492.0, 1516.0, y)) * (np.abs(V[:, 0]) < 95.0)
    V[:, 0] += neck_w * (0.24 * V[:, 0])
    V[:, 2] += neck_w * (0.22 * (V[:, 2] - 2.0))
    # 3a. Very gentle lower-neck anterior envelope (y=1435..1505 ONLY -> crisp jawline, ZERO double chin!)
    low_throat_x = np.exp(-0.5 * (V[:, 0] / 38.0) ** 2) * (np.abs(V[:, 0]) < 58.0)
    low_throat_y = smoothstep(1432.0, 1458.0, y) * (1.0 - smoothstep(1492.0, 1510.0, y))
    low_throat_z = smoothstep(10.0, 30.0, V[:, 2])
    low_throat_w = low_throat_x * low_throat_y * low_throat_z
    t_low = np.clip((y - 1435.0) / 70.0, 0.0, 1.0)
    target_low_z = 45.0 + 9.0 * t_low
    V[:, 2] += low_throat_w * np.maximum(0.0, target_low_z - V[:, 2])
    # Micro central hyoid cushion (covers 2px white cervical fascia pinprick without softening jawline!)
    hyoid_w = np.exp(-0.5 * (V[:, 0] / 16.0) ** 2) * smoothstep(1494.0, 1505.0, y) * (1.0 - smoothstep(1514.0, 1524.0, y)) * smoothstep(18.0, 32.0, V[:, 2])
    V[:, 2] += hyoid_w * np.maximum(0.0, 43.0 - V[:, 2])
    # 3a2. Sleek athletic deltoid-cap wrap (refined feminine shoulders!)
    sh_w = (
        smoothstep(1290.0, 1345.0, y)
        * (1.0 - smoothstep(1425.0, 1465.0, y))
        * smoothstep(145.0, 185.0, np.abs(V[:, 0]))
    )
    V[:, 0] += sh_w * np.sign(V[:, 0]) * 10.0
    V[:, 2] -= sh_w * smoothstep(20.0, -35.0, V[:, 2]) * 8.0
    clav_w = smoothstep(1320.0, 1385.0, y) * (1.0 - smoothstep(1465.0, 1498.0, y)) * (np.abs(V[:, 0]) < 165.0) * smoothstep(-5.0, 45.0, V[:, 2])
    V[:, 2] += clav_w * 13.0
    # 3b. Gentle smooth shin/patella clearance (eliminates knee/shin specks)
    shin_w = (
        smoothstep(120.0, 185.0, y)
        * (1.0 - smoothstep(460.0, 525.0, y))
        * smoothstep(-35.0, -4.0, V[:, 2])
    )
    V[:, 2] += shin_w * 18.0
    # Medial knee & medial ankle clearance (buries Gracilis/Sartorius/GSV & medial malleolus slits!)
    med_knee = (
        smoothstep(375.0, 410.0, y)
        * (1.0 - smoothstep(468.0, 505.0, y))
        * smoothstep(95.0, 58.0, np.abs(V[:, 0]))
        * smoothstep(-65.0, -32.0, V[:, 2])
    )
    V[:, 0] -= med_knee * np.sign(V[:, 0]) * 11.5
    V[:, 2] -= med_knee * smoothstep(-10.0, -35.0, V[:, 2]) * 5.0
    med_ankle = (
        smoothstep(70.0, 95.0, y)
        * (1.0 - smoothstep(130.0, 160.0, y))
        * smoothstep(85.0, 55.0, np.abs(V[:, 0]))
    )
    V[:, 0] -= med_ankle * np.sign(V[:, 0]) * 7.0
    V[:, 2] -= med_ankle * smoothstep(0.0, -35.0, V[:, 2]) * 6.0
    # 3c. Sleek tapered wrist wrap (eliminates wide cuffed wrist flare!)
    wrist_w = smoothstep(840.0, 872.0, y) * (1.0 - smoothstep(948.0, 995.0, y)) * smoothstep(200.0, 232.0, np.abs(V[:, 0]))
    V[:, 2] -= wrist_w * smoothstep(25.0, -10.0, V[:, 2]) * 5.5
    V[:, 0] += wrist_w * np.sign(V[:, 0]) * 2.5
    # 3d. Gentle smooth perineum/groin clearance (anterior pubic +Z clears pudendal veins/arteries;
    #     posterior-cleft -Y strictly below z<54 clears genital branch of genitofemoral nerve without folding!)
    perin_w = smoothstep(735.0, 775.0, y) * (1.0 - smoothstep(865.0, 915.0, y)) * (np.abs(V[:, 0]) < 75.0) * smoothstep(-25.0, 35.0, V[:, 2])
    V[:, 2] += perin_w * 18.0
    perin_drop = (
        smoothstep(765.0, 800.0, y)
        * (1.0 - smoothstep(840.0, 875.0, y))
        * (np.abs(V[:, 0]) < 42.0)
        * smoothstep(10.0, 30.0, V[:, 2])
        * (1.0 - smoothstep(46.0, 56.0, V[:, 2]))
    )
    V[:, 1] -= perin_drop * 15.0
    # 3e. Gentle lateral pectoral & lateral breast contour clearance (clears yellow side specks!)
    pec_w = smoothstep(1180.0, 1235.0, y) * (1.0 - smoothstep(1380.0, 1430.0, y)) * smoothstep(70.0, 125.0, np.abs(V[:, 0])) * (np.abs(V[:, 0]) < 175.0) * smoothstep(10.0, 65.0, V[:, 2])
    V[:, 2] += pec_w * 6.5
    V[:, 0] += pec_w * np.sign(V[:, 0]) * 4.0
    lat_br = (
        smoothstep(1195.0, 1225.0, y)
        * (1.0 - smoothstep(1335.0, 1370.0, y))
        * smoothstep(95.0, 122.0, np.abs(V[:, 0]))
        * (1.0 - smoothstep(155.0, 174.0, np.abs(V[:, 0])))
        * smoothstep(48.0, 88.0, V[:, 2])
    )
    V[:, 0] += lat_br * np.sign(V[:, 0]) * 14.0
    V[:, 2] += lat_br * 7.0
    # 3f. Gentle temple hairline clearance under updo hair (zero right-temple reddish peek)
    temple_w = smoothstep(1640.0, 1665.0, y) * (1.0 - smoothstep(1715.0, 1740.0, y)) * smoothstep(44.0, 60.0, np.abs(V[:, 0])) * smoothstep(-20.0, 50.0, V[:, 2])
    V[:, 0] += temple_w * np.sign(V[:, 0]) * 5.5
    # 4. Gently widen feet & lengthen toes to wrap Z-Anatomy's metatarsals & phalanges cleanly
    foot_w = 1.0 - smoothstep(75.0, 135.0, y)
    V[:, 2] += foot_w * (0.14 * (V[:, 2] - 10.0) + 12.0)
    V[:, 0] += foot_w * (0.12 * (V[:, 0] - np.sign(V[:, 0]) * 95.0))
    # Gently match posterior cranium Z depth (+10mm) and clear Z-Anatomy nasal/perioral/ocular muscles
    # smoothly so ZERO red muscle/cartilage pokes through the face while preserving MakeHuman's beauty!
    back_head = smoothstep(1500.0, 1580.0, y) * smoothstep(10.0, -40.0, V[:, 2])
    V[:, 2] -= back_head * 12.0
    # Smoothly shift face slightly forward & sculpt nasal/philtrum/lip envelope cleanly over Z-Anatomy
    face_front = smoothstep(1510.0, 1545.0, y) * (1.0 - smoothstep(1685.0, 1720.0, y)) * smoothstep(25.0, 75.0, V[:, 2])
    V[:, 2] += face_front * 9.5
    # Local smooth clearance over Z-Anatomy nasal septal/alar cartilage (y~1588..1622, z=118)
    nose_env = np.exp(-0.5 * ((V[:, 0] / 22.0) ** 2 + ((y - 1602.0) / 22.0) ** 2)) * smoothstep(70.0, 100.0, V[:, 2])
    V[:, 2] += nose_env * 8.0
    # Local smooth clearance over Orbicularis oris / philtrum / upper lip (y~1555..1585)
    lip_env = np.exp(-0.5 * ((V[:, 0] / 28.0) ** 2 + ((y - 1572.0) / 18.0) ** 2)) * smoothstep(60.0, 90.0, V[:, 2])
    V[:, 2] += lip_env * 6.5
    # Gentle cheek/jaw fullness matching Z-Anatomy mandible/maxilla (prevents sideburn slivers from below)
    jaw_wrap = smoothstep(1525.0, 1555.0, y) * (1.0 - smoothstep(1615.0, 1645.0, y))
    V[:, 0] *= (1.0 + 0.085 * jaw_wrap)
    # Gentle cheek/jaw fullness matching Z-Anatomy mandible/maxilla (prevents sideburn slivers from below)
    jaw_wrap = smoothstep(1525.0, 1555.0, y) * (1.0 - smoothstep(1615.0, 1645.0, y))
    V[:, 0] *= (1.0 + 0.085 * jaw_wrap)

    # --- Athletic Hourglass Female Fit Sculpting (WHR ~0.65, Hip/Shoulder ~0.88) ---
    # 1. Cinched athletic waist (strictly outside internal oblique max|X|=131.2mm!)
    waist_y = np.exp(-0.5 * ((y - 1082.0) / 56.0) ** 2) * smoothstep(975.0, 1020.0, y) * (1.0 - smoothstep(1135.0, 1185.0, y))
    waist_x = smoothstep(72.0, 118.0, np.abs(V[:, 0])) * (1.0 - smoothstep(162.0, 178.0, np.abs(V[:, 0])))
    V[:, 0] -= np.sign(V[:, 0]) * waist_y * waist_x * 11.0
    # 2. Subtle flat toned anterior abdomen (stays >=126mm, outside Rectus_abdominis 122.1mm!)
    tummy_y = smoothstep(940.0, 990.0, y) * (1.0 - smoothstep(1095.0, 1150.0, y))
    tummy_x = np.exp(-0.5 * (V[:, 0] / 74.0) ** 2) * (np.abs(V[:, 0]) < 112.0)
    tummy_z = smoothstep(65.0, 105.0, V[:, 2])
    V[:, 2] -= tummy_y * tummy_x * tummy_z * 8.5
    # 3. Smooth continuous athletic hip & upper-to-mid thigh curve (NO saddlebag step! WHR ~0.67)
    hip_y = smoothstep(540.0, 740.0, y) * (1.0 - smoothstep(935.0, 1015.0, y)) * np.exp(-0.5 * ((y - 835.0) / 145.0) ** 2)
    hip_x = smoothstep(108.0, 152.0, np.abs(V[:, 0])) * (1.0 - smoothstep(205.0, 224.0, np.abs(V[:, 0])))
    V[:, 0] += np.sign(V[:, 0]) * hip_y * hip_x * 8.5
    # Subtle posterior gluteal roundness
    glute_y = smoothstep(815.0, 860.0, y) * (1.0 - smoothstep(915.0, 955.0, y))
    glute_z = smoothstep(-85.0, -135.0, V[:, 2]) * (np.abs(V[:, 0]) < 165.0)
    V[:, 2] -= glute_y * glute_z * 5.0
    # 4. Sleek tapered outer knees, calves & ankles (preserves inner med_knee/med_ankle clearance!)
    oknee_w = smoothstep(410.0, 445.0, y) * (1.0 - smoothstep(485.0, 520.0, y)) * smoothstep(98.0, 128.0, np.abs(V[:, 0]))
    V[:, 0] -= np.sign(V[:, 0]) * oknee_w * 7.5
    ocalf_w = smoothstep(215.0, 260.0, y) * (1.0 - smoothstep(335.0, 380.0, y)) * smoothstep(112.0, 138.0, np.abs(V[:, 0]))
    V[:, 0] -= np.sign(V[:, 0]) * ocalf_w * 5.5
    oank_w = smoothstep(90.0, 118.0, y) * (1.0 - smoothstep(155.0, 185.0, y)) * smoothstep(90.0, 110.0, np.abs(V[:, 0]))
    V[:, 0] -= np.sign(V[:, 0]) * oank_w * 4.5

    # Place feet cleanly resting near Z-Anatomy floor (ref skin minY=20.1mm)
    body_v_set = sorted(set(v for f in body_faces for v in f))
    body_pts = V[body_v_set]
    print(f'  Posed body bbox X:[{body_pts[:,0].min():.1f},{body_pts[:,0].max():.1f}] '
          f'Y:[{body_pts[:,1].min():.1f},{body_pts[:,1].max():.1f}] '
          f'Z:[{body_pts[:,2].min():.1f},{body_pts[:,2].max():.1f}]')

    # Filter out hidden deep interior mouth-cavity & eye-socket back-wall faces from `body`
    # (prevents internal teeth/tongue/eyeball collisions without touching visible lips/eyelids!)
    kept_faces, kept_fuvs = [], []
    dropped_inner = 0
    for fv, ft in zip(body_faces, body_fuvs):
        uv_c = VT[ft].mean(0)
        y_c = V[fv, 1].mean()
        z_c = V[fv, 2].mean()
        in_mouth_bag = (0.74 < uv_c[0] < 0.96) and (uv_c[1] < 0.19) and (y_c > 1525.0) and (z_c > 45.0) and (z_c < 90.0)
        in_eye_bag = (uv_c[0] < 0.17) and (0.50 < uv_c[1] < 0.67) and (y_c > 1585.0) and (z_c > 35.0) and (z_c < 76.0)
        if in_mouth_bag or in_eye_bag:
            assert y_c > 1520.0 and z_c > 35.0, f'Accidental body face drop at y={y_c}, z={z_c}'
            dropped_inner += 1
            continue
        kept_faces.append(fv)
        kept_fuvs.append(ft)
    body_faces, body_fuvs = kept_faces, kept_fuvs
    print(f'  Dropped {dropped_inner} hidden interior mouth/socket-bag quads')
    # Breast shaping: smooth rounded teardrop contour centered over VH_F_Mammary_adipose_tissue
    breast_refs = read_packed('breast')
    breast_dict = {n: (p, f) for n, p, f in breast_refs}
    for side in ['left', 'right']:
        sgn = 1.0 if side == 'left' else -1.0
        np_p, _ = breast_dict[f'VH_F_Nipple_{side}']
        apex = np_p.mean(0)
        dy_raw = V[:, 1] - (apex[1] - 10.0)
        dy_scale = np.where(dy_raw < 0.0, 56.0, 74.0)
        dx = (V[:, 0] - (apex[0] - sgn * 12.0)) / 84.0
        dy = dy_raw / dy_scale
        r2 = dx * dx + dy * dy
        front = np.clip((V[:, 2] - 35.0) / 48.0, 0.0, 1.0)
        w = np.exp(-0.5 * r2) * front * (V[:, 0] * sgn > 4.0)
        near_apex = np.where((np.abs(V[:, 0] - apex[0]) < 24) & (np.abs(V[:, 1] - apex[1]) < 24) & (V[:, 2] > 60))[0]
        cur_z = float(np.percentile(V[near_apex, 2], 95)) if len(near_apex) else 155.0
        need_z = max(0.0, float(apex[2] + 5.5 - cur_z))
        print(f'  Breast {side}: apexZ={apex[2]:.1f}, current skinZ={cur_z:.1f}, shift=+{need_z:.1f} mm')
        if need_z > 0.5:
            V[:, 2] += w * need_z

    # Subtle body registration check: shift lower torso/pelvis/feet X/Z slightly if needed
    # Save pre-conformed base_V so we can compare & fit .mhclo cleanly AFTER conformance!
    # Step 3: Build 1x Catmull-Clark subdivided mesh (preserving seam UVs!)
    print('=== Step 3: 1x Catmull-Clark subdivision (seam-safe UVs) ===')
    V_sub, UV_sub, T_v, T_uv, used_v = build_subdivided_quad_mesh(V, VT, body_faces, body_fuvs)
    print(f'  Subdivided mesh: {len(V_sub)} verts, {len(UV_sub)} UVs, {len(T_v)} tris')

    # Save intermediate before exact BVH collision conformance
    np.save(OUT / 'base_V_posed.npy', V)
    np.save(OUT / 'V_sub_init.npy', V_sub)
    np.save(OUT / 'UV_sub.npy', UV_sub)
    np.save(OUT / 'T_v.npy', T_v)
    np.save(OUT / 'T_uv.npy', T_uv)
    np.save(OUT / 'used_v.npy', np.array(used_v, dtype=np.int32))

    # Step 4: Fast multi-pass internal clearance conformance (guaranteed outside all internal meshes)
    print('=== Step 4: Conforming skin outside ALL 3009 internal meshes ===')
    # Reuse internal loaded earlier in main()
    # Collect sampled points from every internal mesh (vertices + face centroids)
    int_pts_list = []
    int_is_eye = []
    int_is_breast = []
    for name, p, f in internal:
        is_eye = bool(re.match(r'^(Sclera|Cornea|Iris|Lens)_', name))
        is_br = bool(re.match(r'^VH_F_(Areola|Nipple|Mammary_)', name))
        # Use all verts + face centroids for dense coverage
        pts = np.vstack([p, p[f].mean(1)]) if len(f) < 6000 else p
        int_pts_list.append(pts)
        int_is_eye.append(np.full(len(pts), is_eye, dtype=bool))
        int_is_breast.append(np.full(len(pts), is_br, dtype=bool))
    int_pts = np.vstack(int_pts_list)
    eye_mask = np.concatenate(int_is_eye)
    br_mask = np.concatenate(int_is_breast)
    print(f'  Total internal reference points: {len(int_pts)} (eye={eye_mask.sum()}, breast={br_mask.sum()})')

    # Build sparse graph Laplacian once BEFORE the conformance loop
    from scipy.sparse import coo_matrix, diags
    rows = np.concatenate([T_v[:, 0], T_v[:, 1], T_v[:, 2], T_v[:, 1], T_v[:, 2], T_v[:, 0]])
    cols = np.concatenate([T_v[:, 1], T_v[:, 2], T_v[:, 0], T_v[:, 0], T_v[:, 1], T_v[:, 2]])
    A = coo_matrix((np.ones(len(rows), dtype=np.float32), (rows, cols)), shape=(len(V_sub), len(V_sub))).tocsr()
    A.data[:] = 1.0
    deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1.0)
    A_norm = diags(1.0 / deg) @ A

    # CONSERVATIVE CONFORMANCE (preserves sleek back, triceps, inframammary breast curve, jawline & hands!)
    is_visible_face = (int_pts[:, 1] > 1502.0) & (int_pts[:, 2] > 35.0) & (np.abs(int_pts[:, 0]) < 80.0)
    is_hand_pt = (np.abs(int_pts[:, 0]) > 205.0) & (int_pts[:, 1] < 865.0)
    # Exclude breast pts here — handled by the fold-free +Z envelope below!
    non_face_mask = (int_pts[:, 1] < 1538.0) & (~is_visible_face) & (~is_hand_pt) & (~br_mask)
    non_face_int = int_pts[non_face_mask]
    non_face_br = br_mask[non_face_mask]
    hand_verts = (np.abs(V_sub[:, 0]) > 205.0) & (V_sub[:, 1] < 865.0)
    breast_fold = (V_sub[:, 2] > 85.0) & (V_sub[:, 1] > 1160.0) & (V_sub[:, 1] < 1340.0)
    for it in range(2):
        N_sub = vertex_normals(V_sub, T_v)
        tree_s = cKDTree(V_sub)
        d, j = tree_s.query(non_face_int, k=1, workers=-1)
        diff = non_face_int - V_sub[j]
        signed = np.einsum('ij,ij->i', diff, N_sub[j])
        margin = np.where(non_face_br, 4.0, 2.8)
        need = np.where((d < 16.0) & (signed > -margin) & (signed < 16.0), signed + margin, 0.0)
        hits = np.flatnonzero(need > 0.2)
        print(f'  Smooth trunk/limb pass {it}: {len(hits)} samples, max={need.max():.2f} mm')
        if len(hits) == 0:
            break
        push = np.zeros(len(V_sub), dtype=np.float64)
        np.maximum.at(push, j[hits], np.clip(need[hits], 0.0, 11.0))
        sp = push.copy()
        for _ in range(3):
            sp = np.maximum(push * 0.92, A_norm @ sp)
        for _ in range(4):
            sp = A_norm @ sp
        sp = np.maximum(push * 0.85, sp)
        # Protect visible front face/submental chin, hands/fingers AND front breast crease cleanly!
        face_prot = smoothstep(1502.0, 1528.0, V_sub[:, 1]) * smoothstep(35.0, 55.0, V_sub[:, 2]) * (1.0 - smoothstep(62.0, 80.0, np.abs(V_sub[:, 0])))
        body_ok = (1.0 - smoothstep(1518.0, 1545.0, V_sub[:, 1])) * (1.0 - face_prot) * (~hand_verts) * (~breast_fold)
        # Allow posterior nape up to 1565
        body_ok = np.maximum(body_ok, (1.0 - smoothstep(1560.0, 1585.0, V_sub[:, 1])) * smoothstep(-20.0, -50.0, V_sub[:, 2]))
        sp *= body_ok
        V_sub += N_sub * np.clip(sp, 0.0, 11.0)[:, None]
        # Localized light tangential polish ONLY where pushed (dilated 2 ring hops), excluding breast fold & hands!
        loc_mask = (sp > 0.3).astype(np.float32)
        for _ in range(2):
            loc_mask = np.maximum(loc_mask, ((A @ loc_mask) > 0).astype(np.float32))
        sm_w = (loc_mask * (1.0 - smoothstep(1455.0, 1495.0, V_sub[:, 1])) * (~hand_verts) * (~breast_fold))[:, None]
        V_sm = V_sub.copy()
        for _ in range(2):
            V_sm = 0.78 * V_sm + 0.22 * (A_norm @ V_sm)
        V_sub = V_sub * (1.0 - sm_w) + V_sm * sm_w

    # Dedicated fold-free +Z breast adipose envelope (mathematically monotone -> ZERO self-folds, ZERO yellow crescent!)
    br_pts = int_pts[br_mask]
    # Build smooth 2D maxZ heightfield envelope in (x, y) over [x in -175..175, y in 1160..1400] at 4mm grid
    gx0, gy0, gstep = -180.0, 1152.0, 4.0
    gw, gh = 91, 64  # x: [-180..180], y: [1152..1404]
    env_z = np.full((gh, gw), -1e9, dtype=np.float64)
    # Seed grid from current anterior chest skin so transitions outside breast stay seamless
    ant_chest = (V_sub[:, 2] > 82.0) & (np.abs(V_sub[:, 0]) <= 180.0) & (V_sub[:, 1] >= gy0) & (V_sub[:, 1] <= gy0 + (gh - 1) * gstep)
    ix_s = np.clip(np.rint((V_sub[ant_chest, 0] - gx0) / gstep).astype(np.int32), 0, gw - 1)
    iy_s = np.clip(np.rint((V_sub[ant_chest, 1] - gy0) / gstep).astype(np.int32), 0, gh - 1)
    np.maximum.at(env_z, (iy_s, ix_s), V_sub[ant_chest, 2])
    # Raise grid to clear ALL breast adipose/lobes/areola/nipple samples by +4.8mm
    ix_b = np.clip(np.rint((br_pts[:, 0] - gx0) / gstep).astype(np.int32), 0, gw - 1)
    iy_b = np.clip(np.rint((br_pts[:, 1] - gy0) / gstep).astype(np.int32), 0, gh - 1)
    np.maximum.at(env_z, (iy_b, ix_b), br_pts[:, 2] + 4.8)
    # Fill empty cells with nearest valid value then apply smooth Gaussian blend ONLY above skin
    env_req = np.where(env_z > -1e8, env_z, 0.0)
    # Take max over 3x3 neighborhood first so discrete cell boundaries never leak, then gentle Gaussian
    env_req = ndi.maximum_filter(env_req, size=3)
    env_smooth = ndi.gaussian_filter(env_req, sigma=2.8)
    # Guarantee strict clearance over raw breast points after smoothing
    env_final = np.maximum(env_smooth, ndi.gaussian_filter(np.maximum(env_req, 0.0), sigma=0.75))
    br_vert = (V_sub[:, 2] > 82.0) & (np.abs(V_sub[:, 0]) < 172.0) & (V_sub[:, 1] > 1164.0) & (V_sub[:, 1] < 1392.0)
    bv_idx = np.flatnonzero(br_vert)
    fx = (V_sub[bv_idx, 0] - gx0) / gstep
    fy = (V_sub[bv_idx, 1] - gy0) / gstep
    target_z = ndi.map_coordinates(env_final, [fy, fx], order=1, mode='nearest')
    # Smooth border taper so outside the breast perimeter delta smoothly equals 0
    bx_taper = 1.0 - smoothstep(152.0, 172.0, np.abs(V_sub[bv_idx, 0]))
    by_taper = smoothstep(1164.0, 1184.0, V_sub[bv_idx, 1]) * (1.0 - smoothstep(1372.0, 1392.0, V_sub[bv_idx, 1]))
    lift = np.clip(np.maximum(0.0, target_z - V_sub[bv_idx, 2]) * bx_taper * by_taper, 0.0, 34.0)
    print(f'  Fold-free +Z breast envelope: {(lift > 0.2).sum()} verts lifted, max=+{lift.max():.2f} mm')
    V_sub[bv_idx, 2] += lift

    # Dedicated fold-free lateral +-X breast envelope (eliminates lateral yellow breast specks cleanly!)
    for sgn in (1.0, -1.0):
        ly0, lz0, lstep = 1190.0, 56.0, 4.0
        lh, lw = 45, 31  # y: [1190..1366], z: [56..176]
        env_x = np.zeros((lh, lw), dtype=np.float64)
        bs_mask = (br_pts[:, 0] * sgn > 40.0) & (br_pts[:, 1] >= ly0) & (br_pts[:, 1] <= ly0 + (lh - 1) * lstep) & (br_pts[:, 2] >= lz0) & (br_pts[:, 2] <= lz0 + (lw - 1) * lstep)
        bs = br_pts[bs_mask]
        iy_b = np.clip(np.rint((bs[:, 1] - ly0) / lstep).astype(np.int32), 0, lh - 1)
        iz_b = np.clip(np.rint((bs[:, 2] - lz0) / lstep).astype(np.int32), 0, lw - 1)
        np.maximum.at(env_x, (iy_b, iz_b), sgn * bs[:, 0] + 8.5)
        env_x = ndi.maximum_filter(env_x, size=3)
        env_x = np.maximum(ndi.gaussian_filter(env_x, sigma=3.6), ndi.gaussian_filter(env_x, sigma=0.8))
        sv_mask = (V_sub[:, 0] * sgn > 92.0) & (V_sub[:, 0] * sgn < 174.0) & (V_sub[:, 1] > 1192.0) & (V_sub[:, 1] < 1364.0) & (V_sub[:, 2] > 58.0) & (V_sub[:, 2] < 172.0)
        sv_idx = np.flatnonzero(sv_mask)
        if len(sv_idx):
            fy = (V_sub[sv_idx, 1] - ly0) / lstep
            fz = (V_sub[sv_idx, 2] - lz0) / lstep
            tx_env = ndi.map_coordinates(env_x, [fy, fz], order=1, mode='nearest')
            ty_t = smoothstep(1192.0, 1212.0, V_sub[sv_idx, 1]) * (1.0 - smoothstep(1344.0, 1364.0, V_sub[sv_idx, 1]))
            tz_t = smoothstep(58.0, 74.0, V_sub[sv_idx, 2]) * (1.0 - smoothstep(156.0, 172.0, V_sub[sv_idx, 2]))
            tx_t = smoothstep(92.0, 108.0, sgn * V_sub[sv_idx, 0]) * (1.0 - smoothstep(158.0, 174.0, sgn * V_sub[sv_idx, 0]))
            lift_x = np.maximum(0.0, tx_env - sgn * V_sub[sv_idx, 0]) * ty_t * tz_t * tx_t
            V_sub[sv_idx, 0] += sgn * lift_x
            print(f'  Fold-free lateral breast X (sgn={int(sgn):+d}): {(lift_x > 0.2).sum()} verts, max=+{lift_x.max():.2f} mm')

    # Silky Laplacian polish on outer lateral breast rim (5 passes) + safety re-clamp outside adipose!
    lat_rim = (
        (np.abs(V_sub[:, 0]) > 108.0)
        & (np.abs(V_sub[:, 0]) < 168.0)
        & (V_sub[:, 1] > 1195.0)
        & (V_sub[:, 1] < 1360.0)
        & (V_sub[:, 2] > 62.0)
        & (V_sub[:, 2] < 162.0)
    ).astype(np.float64)[:, None]
    V_lr = V_sub.copy()
    for _ in range(5):
        V_lr = 0.76 * V_lr + 0.24 * (A_norm @ V_lr)
    V_sub = V_sub * (1.0 - lat_rim) + V_lr * lat_rim
    # Safety re-clamp outside lateral VH_F_Mammary_adipose_tissue (+4.5mm)
    for sgn in (1.0, -1.0):
        lat_ad = br_pts[(br_pts[:, 0] * sgn > 105.0) & (br_pts[:, 1] > 1200.0) & (br_pts[:, 1] < 1350.0) & (br_pts[:, 2] > 65.0)]
        if len(lat_ad):
            ly0, lz0, lstep = 1190.0, 56.0, 4.0
            lh, lw = 45, 31
            rc = np.zeros((lh, lw), dtype=np.float64)
            iy_b = np.clip(np.rint((lat_ad[:, 1] - ly0) / lstep).astype(np.int32), 0, lh - 1)
            iz_b = np.clip(np.rint((lat_ad[:, 2] - lz0) / lstep).astype(np.int32), 0, lw - 1)
            np.maximum.at(rc, (iy_b, iz_b), sgn * lat_ad[:, 0] + 4.5)
            rc = ndi.gaussian_filter(ndi.maximum_filter(rc, size=3), sigma=1.1)
            sm = (V_sub[:, 0] * sgn > 102.0) & (V_sub[:, 0] * sgn < 170.0) & (V_sub[:, 1] > 1194.0) & (V_sub[:, 1] < 1360.0) & (V_sub[:, 2] > 62.0) & (V_sub[:, 2] < 166.0)
            si = np.flatnonzero(sm)
            if len(si):
                tx_rc = ndi.map_coordinates(rc, [(V_sub[si, 1] - ly0) / lstep, (V_sub[si, 2] - lz0) / lstep], order=1, mode='nearest')
                V_sub[si, 0] += sgn * np.maximum(0.0, tx_rc - sgn * V_sub[si, 0])

    # Dedicated split palm/wrist vs slender-finger clearance pass (sleek wrists + clean dorsal fingers!)
    hand_int = int_pts[(np.abs(int_pts[:, 0]) > 215.0) & (int_pts[:, 1] < 905.0)]
    hand_zone = (np.abs(V_sub[:, 0]) > 210.0) & (V_sub[:, 1] < 915.0)
    palm_zone = hand_zone & (V_sub[:, 1] >= 802.0)
    finger_zone = hand_zone & (V_sub[:, 1] < 802.0)
    for hi in range(2):
        N_sub = vertex_normals(V_sub, T_v)
        tree_s = cKDTree(V_sub)
        d, j = tree_s.query(hand_int, k=1, workers=-1)
        diff = hand_int - V_sub[j]
        signed = np.einsum('ij,ij->i', diff, N_sub[j])
        is_f = V_sub[j, 1] < 802.0
        is_dorsal_f = is_f & (N_sub[j, 2] < -0.25)
        max_d = np.where(is_f, 9.0, 16.0)
        max_s = np.where(is_f, 9.0, 18.0)
        margin = np.where(is_f, 2.0, 2.4)
        need = np.where((d < max_d) & (signed > -margin) & (signed < max_s), signed + margin, 0.0)
        hits = np.flatnonzero(need > 0.2)
        print(f'  Split hand/finger pass {hi}: {len(hits)} samples (finger={(is_f[hits]).sum()}), max={need.max() if len(hits) else 0.0:.2f} mm')
        if len(hits) == 0:
            break
        push_p = np.zeros(len(V_sub), dtype=np.float64)
        push_f = np.zeros(len(V_sub), dtype=np.float64)
        f_hits = hits[is_f[hits]]
        p_hits = hits[~is_f[hits]]
        if len(p_hits):
            np.maximum.at(push_p, j[p_hits], np.clip(need[p_hits], 0.0, 4.5))
        if len(f_hits):
            f_cap = np.where(is_dorsal_f[f_hits], 6.8, 5.5)
            np.maximum.at(push_f, j[f_hits], np.minimum(need[f_hits], f_cap))
        sp_p = push_p.copy()
        for _ in range(3):
            sp_p = np.maximum(push_p * 0.94, A_norm @ sp_p)
        for _ in range(4):
            sp_p = A_norm @ sp_p
        sp_p = np.maximum(push_p * 0.88, sp_p) * palm_zone
        sp_f = push_f.copy()
        for _ in range(2):
            sp_f = np.maximum(push_f * 0.90, A_norm @ sp_f)
        for _ in range(2):
            sp_f = A_norm @ sp_f
        sp_f = np.maximum(push_f * 0.85, sp_f) * finger_zone
        f_lim = np.where(N_sub[:, 2] < -0.25, 6.8, 5.5)
        disp = np.clip(sp_p, 0.0, 4.5) + np.minimum(np.maximum(sp_f, 0.0), f_lim)
        V_sub += N_sub * disp[:, None]

    # --- High-Craft ZBrush-Grade Anatomical Surface Relief (on 52k-vert V_sub!) ---
    xs, ys, zs = V_sub[:, 0], V_sub[:, 1], V_sub[:, 2]
    ax = np.abs(xs)
    ant_s = smoothstep(20.0, 55.0, zs)
    relief_z = np.zeros(len(V_sub), dtype=np.float64)
    # 1. Suprasternal notch hollow
    relief_z -= 3.2 * np.exp(-0.5 * ((ax / 14.0) ** 2 + ((ys - 1432.0) / 10.0) ** 2)) * smoothstep(45.0, 68.0, zs)
    # 2. Bilateral clavicle ridges + soft infraclavicular hollow
    clav_y = 1426.0 + 0.16 * np.clip(ax - 20.0, 0.0, 130.0)
    clav_band = smoothstep(16.0, 30.0, ax) * (1.0 - smoothstep(132.0, 152.0, ax)) * ant_s
    relief_z += 2.2 * clav_band * np.exp(-0.5 * ((ys - clav_y) / 7.0) ** 2)
    relief_z -= 1.8 * clav_band * np.exp(-0.5 * ((ys - (clav_y - 16.0)) / 9.0) ** 2)
    # 3. Sternocleidomastoid V-lines
    scm_x = 16.0 + 0.38 * np.clip(ys - 1435.0, 0.0, 95.0)
    scm_band = smoothstep(1432.0, 1450.0, ys) * (1.0 - smoothstep(1512.0, 1532.0, ys)) * smoothstep(10.0, 35.0, zs)
    relief_z += 1.4 * scm_band * np.exp(-0.5 * ((ax - scm_x) / 6.5) ** 2)
    # 4. Crisp sternal cleavage valley
    relief_z -= 3.5 * np.exp(-0.5 * (ax / 13.0) ** 2) * smoothstep(1198.0, 1228.0, ys) * (1.0 - smoothstep(1322.0, 1358.0, ys)) * smoothstep(95.0, 125.0, zs)
    # 5. Semicircular inframammary crease tucked beneath each breast
    imc_y = 1196.0 + 0.0042 * (ax - 78.0) ** 2
    imc_band = smoothstep(22.0, 38.0, ax) * (1.0 - smoothstep(122.0, 140.0, ax)) * smoothstep(90.0, 118.0, zs)
    relief_z -= 3.8 * imc_band * np.exp(-0.5 * ((ys - (imc_y - 11.0)) / 8.5) ** 2)
    # 6. Athletic abdomen: linea alba + semilunar grooves + sculpted navel + iliac V-line
    abs_f = smoothstep(95.0, 118.0, zs)
    relief_z -= 2.6 * np.exp(-0.5 * (ax / 8.0) ** 2) * smoothstep(978.0, 1005.0, ys) * (1.0 - smoothstep(1158.0, 1188.0, ys)) * abs_f
    relief_z -= 2.4 * np.exp(-0.5 * ((ax - 58.0) / 10.5) ** 2) * smoothstep(960.0, 995.0, ys) * (1.0 - smoothstep(1140.0, 1170.0, ys)) * abs_f
    relief_z -= 4.0 * np.exp(-0.5 * ((ax / 8.0) ** 2 + ((ys - 971.4) / 8.0) ** 2)) * smoothstep(105.0, 120.0, zs)
    # Iliac / inguinal V-line from ASIS (114, 948) -> pubic tubercle (26, 846)
    v_t = np.clip((ys - 846.0) / (948.0 - 846.0), 0.0, 1.0)
    v_x = 26.0 + v_t * (114.0 - 26.0)
    v_band = smoothstep(840.0, 860.0, ys) * (1.0 - smoothstep(935.0, 958.0, ys)) * smoothstep(75.0, 102.0, zs)
    relief_z -= 2.2 * v_band * np.exp(-0.5 * ((ax - v_x) / 8.5) ** 2)
    # 7. Sculpted knees (patella dome + suprapatellar dimples)
    knee_f = smoothstep(10.0, 26.0, zs)
    relief_z += 2.2 * np.exp(-0.5 * (((ax - 84.0) / 16.0) ** 2 + ((ys - 469.0) / 16.0) ** 2)) * knee_f
    relief_z -= 2.0 * (
        np.exp(-0.5 * (((ax - 64.0) / 9.0) ** 2 + ((ys - 488.0) / 11.0) ** 2))
        + np.exp(-0.5 * (((ax - 104.0) / 9.0) ** 2 + ((ys - 488.0) / 11.0) ** 2))
    ) * knee_f
    # 8. Posterior lumbar spinal furrow + Dimples of Venus
    relief_z += 2.4 * np.exp(-0.5 * (ax / 10.0) ** 2) * smoothstep(995.0, 1040.0, ys) * (1.0 - smoothstep(1315.0, 1365.0, ys)) * smoothstep(-80.0, -115.0, zs)
    relief_z += 2.0 * np.exp(-0.5 * (((ax - 36.0) / 9.0) ** 2 + ((ys - 972.0) / 9.0) ** 2)) * smoothstep(-110.0, -145.0, zs)
    V_sub[:, 2] += relief_z
    print(f'  Applied ZBrush-grade anatomical relief (min={relief_z.min():.2f}, max=+{relief_z.max():.2f} mm)')

    # Print final sculpted hourglass ratios!
    w_x = float(np.abs(V_sub[(V_sub[:,1]>=1055)&(V_sub[:,1]<=1115)&(np.abs(V_sub[:,0])<170), 0]).max())
    h_x = float(np.abs(V_sub[(V_sub[:,1]>=815)&(V_sub[:,1]<=910)&(np.abs(V_sub[:,0])<225), 0]).max())
    s_x = float(np.abs(V_sub[(V_sub[:,1]>=1345)&(V_sub[:,1]<=1410), 0]).max())
    print(f'  FINAL FIT: Waist={w_x:.1f}mm, Hip={h_x:.1f}mm, Shoulder={s_x:.1f}mm | WHR={w_x/h_x:.3f}, Hip/Shoulder={h_x/s_x:.3f}')

    # Propagate exact conformance delta back to base-level body AND helper vertices
    # (high-poly.mhclo & elvs_50s_updo.mhclo reference helper-eye/helper-hair vertices!)
    base_V_final = V.copy()
    delta_body = V_sub[:len(used_v)] - V[used_v]
    base_V_final[used_v] = V_sub[:len(used_v)]
    used_mask = np.zeros(len(V), dtype=bool)
    used_mask[used_v] = True
    non_body = np.flatnonzero(~used_mask)
    if len(non_body) > 0:
        b_tree = cKDTree(V[used_v])
        dists, nbrs = b_tree.query(V[non_body], k=4)
        w = 1.0 / np.maximum(dists, 1e-3)
        w /= w.sum(axis=1, keepdims=True)
        base_V_final[non_body] = V[non_body] + (delta_body[nbrs] * w[:, :, None]).sum(axis=1)

    np.save(OUT / 'V_sub.npy', V_sub)
    np.save(OUT / 'V_sub_prev.npy', V_sub)
    np.save(OUT / 'base_V_final.npy', base_V_final)

    # Step 5: Assign 248 anatomical region labels (smooth majority-vote contours!)
    print('=== Step 5: Transferring & smoothing 248 anatomical skin regions ===')
    ref_skin = read_packed('ref_skin_248')
    ref_names = [n for n, _, _ in ref_skin]
    ref_pts = np.vstack([p for _, p, _ in ref_skin])
    ref_lbl = np.concatenate([np.full(len(p), i, dtype=np.int32) for i, (_, p, _) in enumerate(ref_skin)])
    ref_tree = cKDTree(ref_pts)
    tri_centers = V_sub[T_v].mean(1)
    _, nn = ref_tree.query(tri_centers, k=1, workers=-1)
    face_lbl = ref_lbl[nn].astype(np.int32)

    # Build triangle adjacency (shared edge) for crisp contour smoothing
    edge_tris = {}
    for fi, tri in enumerate(T_v):
        for a, b in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
            k = (int(a), int(b)) if a < b else (int(b), int(a))
            edge_tris.setdefault(k, []).append(fi)
    adj = [[] for _ in range(len(T_v))]
    for tris in edge_tris.values():
        if len(tris) == 2:
            adj[tris[0]].append(tris[1])
            adj[tris[1]].append(tris[0])

    # 5 rounds of majority-vote label smoothing to remove jagged Voronoi saw-teeth
    for rnd in range(5):
        new_lbl = face_lbl.copy()
        changed = 0
        for fi, nbs in enumerate(adj):
            if not nbs:
                continue
            vals = [face_lbl[fi]] + [face_lbl[nb] for nb in nbs]
            best = max(set(vals), key=vals.count)
            if best != face_lbl[fi] and vals.count(best) >= 2:
                new_lbl[fi] = best
                changed += 1
        face_lbl = new_lbl
        print(f'  Region smooth round {rnd+1}: {changed} faces refined')

    # Ensure every single one of the 248 region names has at least 1 triangle (never steal from a singleton!)
    counts = np.bincount(face_lbl, minlength=len(ref_names))
    missing = np.flatnonzero(counts == 0)
    if len(missing) > 0:
        tri_tree = cKDTree(tri_centers)
        reserved = set()
        for ri in missing:
            rc = ref_skin[ri][1].mean(0)
            _, cands = tri_tree.query(rc, k=32)
            picked = None
            for fi in cands:
                fi = int(fi)
                if fi not in reserved and counts[face_lbl[fi]] > 1:
                    picked = fi
                    break
            if picked is None:
                picked = int(cands[0])
            counts[face_lbl[picked]] -= 1
            face_lbl[picked] = ri
            counts[ri] += 1
            reserved.add(picked)
        print(f'  Restored {len(missing)} tiny missing regions')

    final_counts = np.bincount(face_lbl, minlength=len(ref_names))
    assert (final_counts > 0).all(), f'Missing regions: {np.flatnonzero(final_counts == 0)}'
    print(f'  All {len(ref_names)} regions assigned (min={final_counts.min()}, max={final_counts.max()} tris)')

    # Welded smooth normals & crisp sculptural cavity AO in COLOR_0 (range [0.78, 1.00])
    N_sub = vertex_normals(V_sub, T_v)
    # Ambient occlusion proxy from local mean-curvature concavity
    N_blur = A_norm @ N_sub
    concavity = np.clip(-np.einsum('ij,ij->i', V_sub - (A_norm @ V_sub), N_sub), -0.5, 4.0)
    ao = np.clip(1.0 - 0.068 * np.maximum(concavity, 0.0), 0.78, 1.0)
    ao_rgb = np.uint8(np.rint(np.repeat(ao[:, None], 3, axis=1) * 255.0))

    # Write region-split skin binary for Node Draco packer
    skin_meta = []
    skin_chunks = []
    for ri, rname in enumerate(ref_names):
        f_idxs = np.flatnonzero(face_lbl == ri)
        tv = T_v[f_idxs]
        tuv = T_uv[f_idxs]
        # Split cleanly per unique (v_idx, uv_idx) corner
        pairs = np.stack([tv.ravel(), tuv.ravel()], axis=1)
        # Pack pair into int64 key
        keys = pairs[:, 0].astype(np.int64) * 10_000_000 + pairs[:, 1].astype(np.int64)
        uniq_keys, inv = np.unique(keys, return_inverse=True)
        uv_i = (uniq_keys % 10_000_000).astype(np.int32)
        v_i = (uniq_keys // 10_000_000).astype(np.int32)

        pos_r = V_sub[v_i].astype(np.float32)
        nrm_r = N_sub[v_i].astype(np.float32)
        uv_r = UV_sub[uv_i].astype(np.float32)
        # Convert OBJ bottom-left V=0 to glTF top-left V=0
        uv_r[:, 1] = 1.0 - uv_r[:, 1]
        col_r = ao_rgb[v_i]
        idx_r = inv.astype(np.uint32)

        skin_meta.append({
            'name': rname,
            'vertCount': int(len(v_i)),
            'idxCount': int(len(idx_r)),
        })
        skin_chunks.extend([pos_r.tobytes(), nrm_r.tobytes(), uv_r.tobytes(), col_r.tobytes(), idx_r.tobytes()])

    (OUT / 'skin_meta.json').write_text(json.dumps(skin_meta))
    (OUT / 'skin_data.bin').write_bytes(b''.join(skin_chunks))
    print(f'  Wrote skin_data.bin ({sum(len(c) for c in skin_chunks)/1024/1024:.2f} MB) for 248 regions')

    # Step 6: Build PBR skin & portrait textures
    build_skin_textures(base_V_final, UV_sub, T_v, T_uv, breast_dict)
    build_portrait_textures()

    # Step 7: Fit portrait details via MakeHuman .mhclo onto final conformed head!
    print('=== Step 6: Fitting 3D eyes, eyebrows, eyelashes & updo hair ===')
    portrait_parts = []

    def pack_obj_part(name, mat_name, P_obj, VT_obj, faces_obj, fuvs_obj, offset_normal=0.0):
        # Triangulate quads/ngons and split by unique (v, vt)
        tv, tuv = [], []
        for fv, ft in zip(faces_obj, fuvs_obj):
            for j in range(1, len(fv) - 1):
                tv.append([fv[0], fv[j], fv[j + 1]])
                if ft[0] >= 0:
                    tuv.append([ft[0], ft[j], ft[j + 1]])
                else:
                    tuv.append([-1, -1, -1])
        tv = np.array(tv, dtype=np.int32)
        tuv = np.array(tuv, dtype=np.int32)
        N_obj = vertex_normals(P_obj, tv)
        if offset_normal != 0.0:
            P_obj = P_obj + N_obj * offset_normal
        has_uv = (len(VT_obj) > 0) and (tuv[0, 0] >= 0)
        if has_uv:
            keys = tv.ravel().astype(np.int64) * 10_000_000 + tuv.ravel().astype(np.int64)
            uk, inv = np.unique(keys, return_inverse=True)
            v_i = (uk // 10_000_000).astype(np.int32)
            u_i = (uk % 10_000_000).astype(np.int32)
            uv_arr = VT_obj[u_i].astype(np.float32)
            uv_arr[:, 1] = 1.0 - uv_arr[:, 1]
        else:
            uk, inv = np.unique(tv.ravel(), return_inverse=True)
            v_i = uk.astype(np.int32)
            uv_arr = None
        pos_arr = P_obj[v_i].astype(np.float32)
        nrm_arr = N_obj[v_i].astype(np.float32)
        idx_arr = inv.astype(np.uint32)
        portrait_parts.append((name, mat_name, pos_arr, nrm_arr, uv_arr, idx_arr))
        print(f'  Packed {name} ({mat_name}): {len(pos_arr)} verts, {len(idx_arr)//3} tris, '
              f'Y:[{pos_arr[:,1].min():.1f},{pos_arr[:,1].max():.1f}] Z:[{pos_arr[:,2].min():.1f},{pos_arr[:,2].max():.1f}]')

    # Eyes: drop MakeHuman's opaque white outer cornea-bulge shell (UV in bottom-right white dot)
    # Keep ONLY the 530 vivid inner sclera+iris faces — Three.js clearcoat:1.0 supplies glossy cornea!
    ep, euv, ef, efuv = fit_mhclo(BASE / 'mh/eyes/high-poly/high-poly.mhclo', base_V_final)
    left_f, left_fuv, right_f, right_fuv = [], [], [], []
    dropped_cornea = 0
    for fv, ft in zip(ef, efuv):
        uv_m = euv[ft].mean(0)
        if uv_m[0] > 0.82 and uv_m[1] < 0.22:
            dropped_cornea += 1
            continue
        cx = ep[fv, 0].mean()
        if cx >= 0:
            left_f.append(fv); left_fuv.append(ft)
        else:
            right_f.append(fv); right_fuv.append(ft)
    print(f'  Eyes: dropped {dropped_cornea} opaque outer cornea faces, kept {len(left_f)}L + {len(right_f)}R vivid iris/sclera faces')
    pack_obj_part('VH_F_Eyeball_cosmetic_Left', 'Female_Eye_PBR', ep, euv, left_f, left_fuv)
    pack_obj_part('VH_F_Eyeball_cosmetic_Right', 'Female_Eye_PBR', ep, euv, right_f, right_fuv)

    # 3D sculpted Eyebrows (CC0 Mindfront 09)
    bp, buv, bf, bfuv = fit_mhclo(BASE / 'extracted/eyebrows01_cc0/eyebrows/mindfront_eyebrows_09/mindfront_eyebrows_09.mhclo', base_V_final)
    pack_obj_part('VH_F_Eyebrows_cosmetic', 'Female_Eyebrows_PBR', bp, buv, bf, bfuv, offset_normal=0.25)

    # 3D sculpted Eyelashes (CC0 Mindfront 04)
    lp, luv, lf, lfuv = fit_mhclo(BASE / 'extracted/eyelashes01_cc0/eyelashes/mindfront_eyelashes_04/mindfront_eyelashes_04.mhclo', base_V_final)
    pack_obj_part('VH_F_Eyelashes_cosmetic', 'Female_Eyelashes_PBR', lp, luv, lf, lfuv, offset_normal=0.05)

    # Pulled-back brunette updo hair (CC-BY Elvaerwyn 50s updo) — seamless temple coverage!
    hp, huv, hf, hfuv = fit_mhclo(BASE / 'extracted/hair02_ccby/hair/elvs_50s_updo/elvs_50s_updo.mhclo', base_V_final)
    hc = hp.mean(0)
    hp[:, 0] = hc[0] + (hp[:, 0] - hc[0]) * 1.052
    hp[:, 1] -= 1.8
    hp[:, 2] = hc[2] + (hp[:, 2] - hc[2]) * 1.035 + 1.5
    pack_obj_part('VH_F_Hair_cosmetic', 'Female_Hair_PBR', hp, huv, hf, hfuv, offset_normal=1.5)

    p_meta = []
    p_chunks = []
    for name, mat_name, pos_a, nrm_a, uv_a, idx_a in portrait_parts:
        p_meta.append({
            'name': name,
            'material': mat_name,
            'vertCount': int(len(pos_a)),
            'idxCount': int(len(idx_a)),
            'hasUV': uv_a is not None,
        })
        p_chunks.append(pos_a.tobytes())
        p_chunks.append(nrm_a.tobytes())
        if uv_a is not None:
            p_chunks.append(uv_a.tobytes())
        p_chunks.append(idx_a.tobytes())
    (OUT / 'portrait_meta.json').write_text(json.dumps(p_meta))
    (OUT / 'portrait_data.bin').write_bytes(b''.join(p_chunks))
    print(f'  Wrote portrait_data.bin ({sum(len(c) for c in p_chunks)/1024/1024:.2f} MB)')
    print('DONE buildRealisticFemaleSkin.py!')


if __name__ == '__main__':
    main()
