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


def load_target_gz(path, V, weight=1.0):
    V = V.copy()
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            p = line.split()
            V[int(p[0])] += [float(p[1]) * weight, float(p[2]) * weight, float(p[3]) * weight]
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
    rough = np.full((NH, NW), 0.52, dtype=np.float32)  # luminous satin sculptural body skin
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
    print('=== Step 1: Load MakeHuman base.obj + 12 official CC0 MPFB2 athletic female targets ===')
    V0, VT, body_faces, body_fuvs, groups = load_obj(BASE / 'mpfb/3dobjs/base.obj', keep_group='body')
    _, _, _, _, all_groups = load_obj(BASE / 'mpfb/3dobjs/base.obj')
    # Collect joint centroids from original vertex indices inside base.obj
    raw_V, _, raw_faces, _, raw_groups = load_obj(BASE / 'mpfb/3dobjs/base.obj')
    target_blend = [
        ('caucasian-female-young.target.gz', 1.00),
        ('universal-female-young-maxmuscle-minweight.target.gz', 0.42),
        ('female-young-maxmuscle-minweight-idealproportions.target.gz', 0.50),
        ('female-young-maxmuscle-minweight-averagecup-maxfirmness.target.gz', 0.75),
        ('buttocks-volume-decr.target.gz', 0.65),
        ('measure-waist-circ-decr.target.gz', 0.25),
        ('measure-hips-circ-incr.target.gz', 0.30),
        ('pelvis-tone-incr.target.gz', 0.28),
        ('neck-double-decr.target.gz', 0.55),
    ]
    V_mh = raw_V.copy()
    for fname, wt in target_blend:
        tpath = BASE / 'mpfb/targets' / fname
        V_mh = load_target_gz(tpath, V_mh, weight=wt)
        print(f'  + {fname} (w={wt:.2f})')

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
        # Track all 20 finger joint landmarks rigidly alongside the arm LBS chain
        finger_joints = {
            d: [jnow(f'joint-{b_suf.lower()}-finger-{d}-{k}') for k in range(1, 5)]
            for d in range(1, 6)
        }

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
        for d in range(1, 6):
            finger_joints[d] = [xform_pt(M_ua, p) for p in finger_joints[d]]

        R_la = rot_align(ha2 - el2, za_wr - za_el)
        M_la = mat4_about(el2, R_la)
        la_bones = [k for k in wmap if (k.endswith(f'.{b_suf}') and any(p in k for p in ['lowerarm', 'wrist', 'metacarpal', 'finger']))]
        V = apply_lbs_transform_group(V, wmap, la_bones, M_la)
        el3 = el2
        ha3 = xform_pt(M_la, ha2)
        for d in range(1, 6):
            finger_joints[d] = [xform_pt(M_la, p) for p in finger_joints[d]]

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
            M_sup1 = mat4_about(el3, R_sup1)
            M_sup2 = mat4_about(ha3, R_sup2)
            hand_bones = [k for k in wmap if k.endswith(f'.{b_suf}') and any(p in k for p in ['wrist', 'metacarpal', 'finger'])]
            V = apply_lbs_transform_group(V, wmap, [f'lowerarm02.{b_suf}'] + hand_bones, M_sup1)
            V = apply_lbs_transform_group(V, wmap, hand_bones, M_sup2)
            for d in range(1, 6):
                finger_joints[d] = [xform_pt(M_sup2, xform_pt(M_sup1, p)) for p in finger_joints[d]]

        # Smooth radial forearm wrap (1.06x around elbow->wrist centerline) + gentle -3.5mm Z alignment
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
        V = V + fa_w[:, None] * (0.06 * (V - closest) + np.array([0.0, 0.0, -3.5]))

        # Subtle radial upper-arm wrap (1.05x around shoulder->elbow centerline) clears posterior triceps dots
        ua_only = [k for k in wmap if k.endswith(f'.{b_suf}') and 'upperarm' in k]
        ua_w = np.zeros(len(V), dtype=np.float64)
        for ub in ua_only:
            idxs, ws = wmap[ub]
            ua_w[idxs] += ws
        ua_w = np.clip(ua_w, 0.0, 1.0)
        u_seg = el2 - sh
        u_len2 = max(float(np.dot(u_seg, u_seg)), 1e-6)
        t_u = np.clip((V - sh) @ u_seg / u_len2, 0.0, 1.0)
        u_closest = sh + t_u[:, None] * u_seg
        V = V + ua_w[:, None] * (0.05 * (V - u_closest))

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

        # Match hand & finger skeleton smoothly with strict ISOTROPIC scaling (ZERO Z bloat!)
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
                za_min = np.array(lm[f'hand_skeleton_{side}']['min']) - np.array([6.0, 7.0, 6.0])
                za_max = np.array(lm[f'hand_skeleton_{side}']['max']) + np.array([6.0, 7.0, 6.0])
                for fn in (f'Dorsal_fascia_of_hand_{side}', f'Palmar_aponeurosis_{side}'):
                    if fn in internal_dict:
                        fp = internal_dict[fn]
                        za_min = np.minimum(za_min, fp.min(0) - np.array([3.0, 3.0, 3.5]))
                        za_max = np.maximum(za_max, fp.max(0) + np.array([3.0, 3.0, 3.5]))
                za_c = 0.5 * (za_min + za_max); za_sz = za_max - za_min
                za_c[2] -= 1.0
                s_hd = float(np.clip(np.median(za_sz / mh_sz), 0.98, 1.12))
                target_hd = za_c + (V - mh_c) * s_hd
                V = V + hd_w[:, None] * np.clip(target_hd - V, -50.0, 50.0)
                for d in range(1, 6):
                    finger_joints[d] = [
                        p + np.clip((za_c + (p - mh_c) * s_hd) - p, -50.0, 50.0)
                        for p in finger_joints[d]
                    ]

        # True hierarchical 3-bone finger LBS using exact inter-phalanx centroid joints
        # (avoids unstable single-bone SVD twisting and aligns every phalanx naturally!)
        for d in range(1, 6):
            word = digit_words[d]
            if d == 1:
                seg_names = [
                    f'First_metacarpal_bone_{side}',
                    f'Proximal_phalanx_of_{word}_finger_of_hand_{side}',
                    f'Distal_phalanx_of_{word}_finger_of_hand_{side}',
                ]
            else:
                seg_names = [
                    f'Proximal_phalanx_of_{word}_finger_of_hand_{side}',
                    f'Middle_phalanx_of_{word}_finger_of_hand_{side}',
                    f'Distal_phalanx_of_{word}_finger_of_hand_{side}',
                ]
            fj = finger_joints[d]
            if any(n not in internal_dict for n in seg_names):
                continue
            c0, c1, c2 = (internal_dict[n].mean(0) for n in seg_names)
            if d == 1:
                za_j = [
                    0.55 * c0 + 0.45 * c1,
                    0.15 * c0 + 0.85 * c1,
                    0.5 * (c1 + c2),
                    c2 + 0.65 * (c2 - c1),
                ]
            else:
                za_j = [
                    c0 - 0.5 * (c1 - c0),
                    0.5 * (c0 + c1),
                    0.5 * (c1 + c2),
                    c2 + 0.5 * (c2 - c1),
                ]

            dg_all_bones = [f'finger{d}-1.{b_suf}', f'finger{d}-2.{b_suf}', f'finger{d}-3.{b_suf}']
            if d == 1 and f'metacarpal1.{b_suf}' in wmap:
                dg_all_bones.append(f'metacarpal1.{b_suf}')
            root_shift = np.clip(za_j[0] - fj[0], -30.0, 30.0)
            V = apply_lbs_transform_group(V, wmap, dg_all_bones, make_mat4(np.eye(3), root_shift))
            fj = [p + root_shift for p in fj]

            # Align each phalanx segment sequentially along inter-phalanx centroid vectors
            for s_idx in range(3):
                mh_dir = fj[s_idx + 1] - fj[s_idx]
                za_dir = za_j[s_idx + 1] - za_j[s_idx]
                if np.linalg.norm(mh_dir) < 1e-3 or np.linalg.norm(za_dir) < 1e-3:
                    continue
                R_seg = rot_align(mh_dir, za_dir)
                M_seg = mat4_about(fj[s_idx], R_seg)
                child_bones = [f'finger{d}-{k}.{b_suf}' for k in range(s_idx + 1, 4)]
                if d == 1 and s_idx == 0 and f'metacarpal1.{b_suf}' in wmap:
                    child_bones.append(f'metacarpal1.{b_suf}')
                V = apply_lbs_transform_group(V, wmap, child_bones, M_seg)
                for k in range(s_idx + 1, 4):
                    fj[k] = xform_pt(M_seg, fj[k])

            # Match overall digit length gently along posed axis + subtle 1.04x radial wrap
            dg_w = np.zeros(len(V), dtype=np.float64)
            for db in dg_all_bones:
                if db in wmap:
                    idxs, ws = wmap[db]
                    dg_w[idxs] += ws
            dg_w = np.clip(dg_w, 0.0, 1.0)
            p_start, p_end = fj[0], fj[3]
            d_axis = p_end - p_start
            d_len = float(np.linalg.norm(d_axis))
            za_len = float(np.linalg.norm(za_j[3] - za_j[0]))
            if d_len > 1e-3:
                d_hat = d_axis / d_len
                scale_len = float(np.clip(za_len / d_len, 0.90, 1.15))
                rel = V - p_start
                proj = rel @ d_hat
                perp = rel - proj[:, None] * d_hat
                target_dg = p_start + (proj * scale_len)[:, None] * d_hat + (1.14 if d == 1 else 1.08) * perp
                V = V + dg_w[:, None] * (target_dg - V)

            # Exact centroid recenter so every phalanx bone sits dead-center inside its finger tube
            dg_core = np.flatnonzero(body_v_mask & (dg_w > 0.35))
            if len(dg_core) > 4:
                za_digit_pts = np.vstack([internal_dict[n] for n in (seg_names[1:] if d == 1 else seg_names)])
                exact_shift = np.clip(za_digit_pts.mean(0) - V[dg_core].mean(0), -20.0, 20.0)
                exact_shift[2] -= 0.5
                V = apply_lbs_transform_group(V, wmap, dg_all_bones, make_mat4(np.eye(3), exact_shift))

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
    # Compute arm bone weight once BEFORE torso_z_shift (prevents shoving hands/wrists/thumbs +24mm forward!)
    arm_w = np.zeros(len(V), dtype=np.float64)
    for bname, (idxs, ws) in wmap.items():
        if re.search(r'upperarm|lowerarm|wrist|metacarpal|finger', bname):
            arm_w[idxs] += ws
    arm_w = np.clip(arm_w, 0.0, 1.0)
    is_trunk_v = np.clip(1.0 - arm_w * 2.0, 0.0, 1.0)

    # --- Minimal C2-Smooth Macro Registration (ZERO ad-hoc goiter, shelf, crease, or pinch hacks!) ---
    # Artist-sculpted MPFB2 morphs supply the true hourglass waist, hips, neck, flat abdomen & firm breasts.
    # Smooth continuous sagittal offset aligns trunk/abdomen cleanly ahead of Rectus_abdominis (Z=122.1)
    # and tapers smoothly into the clavicular base (ending below the chin -> ZERO throat goiter!).
    head_fade = 1.0 - smoothstep(1380.0, 1515.0, y)
    ant_mask = smoothstep(-25.0, 45.0, V[:, 2])
    torso_z_shift = is_trunk_v * head_fade * ant_mask * (
        16.0 * smoothstep(200.0, 480.0, y) * (1.0 - smoothstep(680.0, 960.0, y))
        + 24.0 * smoothstep(680.0, 880.0, y) * (1.0 - smoothstep(1360.0, 1505.0, y))
    )
    V[:, 2] += torso_z_shift

    # Gentle C2 trunk/back envelope aligned to Z-Anatomy skeleton (avoid artificial gluteal Z-bloat!)
    torso_mask = head_fade * smoothstep(90.0, 260.0, y)
    limb_mask = (np.abs(V[:, 0]) > 170.0) & (y < 1420.0)
    trunk_w = torso_mask * (~limb_mask)
    back_fade = 1.0 - smoothstep(1270.0, 1400.0, y)
    glute_band = smoothstep(700.0, 770.0, y) * (1.0 - smoothstep(930.0, 1020.0, y))
    glute_keep = 1.0 - 0.85 * glute_band
    back_trunk = trunk_w * smoothstep(10.0, -50.0, V[:, 2]) * back_fade * glute_keep
    V[:, 2] -= back_trunk * 9.0
    V[:, 2] += trunk_w * np.where(V[:, 2] < 0.0, back_fade * glute_keep, 1.0) * (0.12 * V[:, 2])

    # Smooth posterior nape clearance (untouched anterior neck & jawline -> ZERO throat goiter!)
    nape_w = (
        smoothstep(1485.0, 1530.0, y)
        * (1.0 - smoothstep(1605.0, 1635.0, y))
        * (np.abs(V[:, 0]) < 65.0)
        * smoothstep(-25.0, -55.0, V[:, 2])
    )
    V[:, 2] -= nape_w * 9.0

    # Sleek feminine shoulder cap wrap
    sh_w = (
        smoothstep(1290.0, 1345.0, y)
        * (1.0 - smoothstep(1425.0, 1465.0, y))
        * smoothstep(145.0, 185.0, np.abs(V[:, 0]))
    )
    V[:, 0] += sh_w * np.sign(V[:, 0]) * 8.0
    V[:, 2] -= sh_w * smoothstep(20.0, -35.0, V[:, 2]) * 6.0

    # Gentle smooth shin, medial knee & medial ankle clearance
    shin_w = (
        smoothstep(120.0, 185.0, y)
        * (1.0 - smoothstep(460.0, 525.0, y))
        * smoothstep(-35.0, -4.0, V[:, 2])
    )
    V[:, 2] += shin_w * 14.0
    med_knee = (
        smoothstep(375.0, 410.0, y)
        * (1.0 - smoothstep(468.0, 505.0, y))
        * smoothstep(95.0, 58.0, np.abs(V[:, 0]))
        * smoothstep(-65.0, -32.0, V[:, 2])
    )
    V[:, 0] -= med_knee * np.sign(V[:, 0]) * 10.0
    V[:, 2] -= med_knee * smoothstep(-10.0, -35.0, V[:, 2]) * 4.0
    med_ankle = (
        smoothstep(70.0, 95.0, y)
        * (1.0 - smoothstep(130.0, 160.0, y))
        * smoothstep(85.0, 55.0, np.abs(V[:, 0]))
    )
    V[:, 0] -= med_ankle * np.sign(V[:, 0]) * 6.5
    V[:, 2] -= med_ankle * smoothstep(0.0, -35.0, V[:, 2]) * 5.0

    # C-infinity lateral ribcage width adjustment strictly on trunk vertices (clears ribs 5-7 without touching arms/waist!)
    rib_g = is_trunk_v * np.exp(-0.5 * ((y - 1265.0) / 85.0) ** 2) * smoothstep(75.0, 118.0, np.abs(V[:, 0]))
    V[:, 0] += np.sign(V[:, 0]) * rib_g * 16.0

    # Smooth anterior mons pubis alignment (+22mm Z) + inferior perineal floor drop (-38mm Y strictly below Z<96, matching ref_skin_248!)
    perin_g = (
        np.exp(-0.5 * ((V[:, 0] / 60.0) ** 2 + ((y - 825.0) / 60.0) ** 2))
        * smoothstep(45.0, 88.0, V[:, 2])
    )
    V[:, 2] += perin_g * 22.0
    crotch_floor = (
        np.exp(-0.5 * ((V[:, 0] / 58.0) ** 2 + ((y - 815.0) / 60.0) ** 2))
        * smoothstep(-45.0, 10.0, V[:, 2])
        * (1.0 - smoothstep(72.0, 98.0, V[:, 2]))
    )
    V[:, 1] -= crotch_floor * 46.0

    # Tiny midline submental cushion (+4.0mm strictly over 7-vert cervical fascia pinprick; ~30mm behind chin -> invisible in profile!)
    subm_g = np.exp(-0.5 * ((V[:, 0] / 14.0) ** 2 + ((y - 1520.0) / 10.0) ** 2)) * smoothstep(24.0, 38.0, V[:, 2])
    V[:, 2] += subm_g * 4.0

    # Gentle temple hairline clearance under updo hair
    temple_w = smoothstep(1640.0, 1665.0, y) * (1.0 - smoothstep(1715.0, 1740.0, y)) * smoothstep(44.0, 60.0, np.abs(V[:, 0])) * smoothstep(-20.0, 50.0, V[:, 2])
    V[:, 0] += temple_w * np.sign(V[:, 0]) * 5.5

    # Gently widen feet & lengthen toes to wrap Z-Anatomy metatarsals & phalanges cleanly
    foot_w = 1.0 - smoothstep(75.0, 135.0, y)
    V[:, 2] += foot_w * (0.14 * (V[:, 2] - 10.0) + 12.0)
    V[:, 0] += foot_w * (0.12 * (V[:, 0] - np.sign(V[:, 0]) * 95.0))

    # Proven face/cranium registration (keeps sculpted MakeHuman face completely clean!)
    back_head = smoothstep(1500.0, 1580.0, y) * smoothstep(10.0, -40.0, V[:, 2])
    V[:, 2] -= back_head * 12.0
    face_front = smoothstep(1510.0, 1545.0, y) * (1.0 - smoothstep(1685.0, 1720.0, y)) * smoothstep(25.0, 75.0, V[:, 2])
    V[:, 2] += face_front * 9.5
    nose_env = np.exp(-0.5 * ((V[:, 0] / 22.0) ** 2 + ((y - 1602.0) / 22.0) ** 2)) * smoothstep(70.0, 100.0, V[:, 2])
    V[:, 2] += nose_env * 8.0
    lip_env = np.exp(-0.5 * ((V[:, 0] / 28.0) ** 2 + ((y - 1572.0) / 18.0) ** 2)) * smoothstep(60.0, 90.0, V[:, 2])
    V[:, 2] += lip_env * 6.5
    jaw_wrap = smoothstep(1525.0, 1555.0, y) * (1.0 - smoothstep(1615.0, 1645.0, y))
    V[:, 0] *= (1.0 + 0.085 * jaw_wrap)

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
    # Crisp inframammary-preserving mound lift + under-breast crease tuck + sleek upper-chest tuck
    breast_refs = read_packed('breast')
    breast_dict = {n: (p, f) for n, p, f in breast_refs}
    for side in ['left', 'right']:
        sgn = 1.0 if side == 'left' else -1.0
        np_p, _ = breast_dict[f'VH_F_Nipple_{side}']
        ad_p, _ = breast_dict[f'VH_F_Mammary_adipose_tissue_{side}']
        apex = np_p.mean(0)
        cx = float(0.5 * (apex[0] + ad_p.mean(0)[0]))
        front = smoothstep(28.0, 78.0, V[:, 2])
        side_pos = (V[:, 0] * sgn > 8.0)
        imf_mask = smoothstep(1206.0, 1226.0, V[:, 1])
        up_mask = 1.0 - smoothstep(1292.0, 1345.0, V[:, 1])
        lat_mask = np.exp(-0.5 * ((V[:, 0] - cx) / 56.0) ** 2) * side_pos
        w = imf_mask * up_mask * lat_mask * front
        near_apex = np.where((np.abs(V[:, 0] - apex[0]) < 24) & (np.abs(V[:, 1] - apex[1]) < 24) & (V[:, 2] > 60))[0]
        cur_z = float(np.percentile(V[near_apex, 2], 95)) if len(near_apex) else 155.0
        need_z = max(0.0, float(apex[2] + 6.0 - cur_z))
        print(f'  Breast {side}: apexZ={apex[2]:.1f}, current skinZ={cur_z:.1f}, shift=+{need_z:.1f} mm')
        if need_z > 0.5:
            V[:, 2] += w * need_z
        # Subtle rounded lower-pole fullness (peaks at Y=1238, fades cleanly to 0 at Y=1208 & Y=1278)
        lo_full = (
            np.exp(-0.5 * ((V[:, 1] - 1238.0) / 17.0) ** 2)
            * smoothstep(1208.0, 1220.0, V[:, 1])
            * (1.0 - smoothstep(1262.0, 1278.0, V[:, 1]))
            * lat_mask
            * front
        )
        V[:, 2] += lo_full * 3.5
        # Gentle lateral ellipsoidal wrap (+X)
        V[:, 0] += sgn * w * 6.0

    # Crisp Inframammary Fold & Ribcage Tuck (Y=1152..1218) — removes tent ramp below breast smoothly!
    front_all = smoothstep(28.0, 78.0, V[:, 2])
    chest_x_imf = smoothstep(18.0, 44.0, np.abs(V[:, 0])) * (1.0 - smoothstep(130.0, 155.0, np.abs(V[:, 0])))
    imf_tuck = (
        np.exp(-0.5 * ((V[:, 1] - 1196.0) / 17.0) ** 2)
        * smoothstep(1152.0, 1182.0, V[:, 1])
        * (1.0 - smoothstep(1204.0, 1220.0, V[:, 1]))
        * chest_x_imf
        * front_all
    )
    V[:, 2] -= imf_tuck * 4.8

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
        if is_br:
            # Dense sampling (verts + face centroids + edge midpoints) so a true 2 mm clearance has no gaps
            pts = np.vstack([p, p[f].mean(1), 0.5 * (p[f[:, 0]] + p[f[:, 1]]), 0.5 * (p[f[:, 1]] + p[f[:, 2]]), 0.5 * (p[f[:, 2]] + p[f[:, 0]])])
        else:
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

    # --- UNIFORM 5.0 mm SKIN-TO-STRUCTURE GAP (shrink-wrap capped at 5 mm, applied BEFORE clearance so poking is re-cleared after) ---
    TARGET_GAP = 5.0
    N0 = vertex_normals(V_sub, T_v)
    sw_pts = int_pts[(~eye_mask) & (int_pts[:, 1] < 1500.0)]
    d0, j0 = cKDTree(V_sub).query(sw_pts, k=1, workers=-1)
    diff0 = sw_pts - V_sub[j0]
    s0 = np.einsum('ij,ij->i', diff0, N0[j0])
    lat0 = np.linalg.norm(diff0 - s0[:, None] * N0[j0], axis=1)
    cone = (lat0 < 6.0) & (s0 > -40.0) & (s0 < 40.0)
    inside0 = cone & (s0 < 0.0)
    depth0 = np.full(len(V_sub), np.inf)
    np.minimum.at(depth0, j0[inside0], -s0[inside0])
    maxs0 = np.full(len(V_sub), -np.inf)
    np.maximum.at(maxs0, j0[cone], s0[cone])
    known0 = np.isfinite(depth0) & (maxs0 < -TARGET_GAP)
    shr_num = np.where(known0, np.clip(depth0 - TARGET_GAP, 0.0, 5.0), 0.0)
    shr_den = known0.astype(np.float64)
    for _ in range(25):
        shr_num = A_norm @ shr_num
        shr_den = A_norm @ shr_den
    shr = np.where(shr_den > 1e-3, shr_num / np.maximum(shr_den, 1e-3), 0.0) * smoothstep(0.02, 0.30, shr_den)
    hand_foot0 = ((np.abs(V_sub[:, 0]) > 205.0) & (V_sub[:, 1] < 905.0)) | (V_sub[:, 1] < 120.0)
    shr *= (1.0 - smoothstep(1415.0, 1485.0, V_sub[:, 1])) * (~hand_foot0)
    V_sub -= N0 * shr[:, None]
    print(f'  Shrink-wrap to {TARGET_GAP} mm gap: {(shr > 0.3).sum()} verts moved, mean={shr[shr > 0.3].mean():.2f} mm, max={shr.max():.2f} mm')

    # CLEAN LAPLACIAN-SMOOTHED CONFORMANCE (ZERO hard binary walls, isolated trunk vs arm trees!)
    is_visible_face = (int_pts[:, 1] > 1508.0) & (int_pts[:, 2] > 30.0) & (np.abs(int_pts[:, 0]) < 82.0)
    is_finger_pt = (np.abs(int_pts[:, 0]) > 205.0) & (int_pts[:, 1] < 945.0)
    non_face_mask = (int_pts[:, 1] < 1538.0) & (~is_visible_face) & (~is_finger_pt) & (~br_mask)
    non_face_int = int_pts[non_face_mask]

    # Propagate arm_w onto subdivided mesh V_sub so trunk and arm never cross-talk!
    arm_w_sub = np.zeros(len(V_sub), dtype=np.float64)
    arm_w_sub[:len(used_v)] = arm_w[used_v]
    for _ in range(3):
        arm_w_sub = np.maximum(arm_w_sub, 0.0)
        blended = A_norm @ arm_w_sub
        arm_w_sub[len(used_v):] = blended[len(used_v):]
    is_arm_sub = arm_w_sub > 0.35
    arm_sub_idx = np.flatnonzero(is_arm_sub)
    trunk_sub_idx = np.flatnonzero(~is_arm_sub)

    # Partition non_face_int cleanly into arm vs trunk samples
    base_used_tree = cKDTree(V[used_v])
    _, nearest_base = base_used_tree.query(non_face_int, k=1, workers=-1)
    is_arm_int = (arm_w[used_v][nearest_base] > 0.35) | (
        (np.abs(non_face_int[:, 0]) > 168.0) & (non_face_int[:, 1] < 1430.0) & (non_face_int[:, 1] > 805.0)
    )
    arm_int = non_face_int[is_arm_int]
    trunk_int = non_face_int[~is_arm_int]
    print(f'  Isolated trees: trunk_int={len(trunk_int)} vs {len(trunk_sub_idx)} verts | arm_int={len(arm_int)} vs {len(arm_sub_idx)} verts')

    # Smooth C2 exclusion masks (eliminates hard crease lines at wrists, neck base, and breast borders!)
    hand_excl = smoothstep(195.0, 215.0, np.abs(V_sub[:, 0])) * (1.0 - smoothstep(875.0, 935.0, V_sub[:, 1]))
    br_excl = (
        smoothstep(72.0, 96.0, V_sub[:, 2])
        * smoothstep(1206.0, 1224.0, V_sub[:, 1])
        * (1.0 - smoothstep(1308.0, 1340.0, V_sub[:, 1]))
        * smoothstep(24.0, 48.0, np.abs(V_sub[:, 0]))
        * (1.0 - smoothstep(162.0, 182.0, np.abs(V_sub[:, 0])))
    )
    for it in range(3):
        N_sub = vertex_normals(V_sub, T_v)
        push = np.zeros(len(V_sub), dtype=np.float64)
        total_hits = 0
        max_need = 0.0
        for pts_grp, sub_idx in ((trunk_int, trunk_sub_idx), (arm_int, arm_sub_idx)):
            if len(pts_grp) == 0 or len(sub_idx) == 0:
                continue
            tree_grp = cKDTree(V_sub[sub_idx])
            d, j_local = tree_grp.query(pts_grp, k=1, workers=-1)
            j = sub_idx[j_local]
            diff = pts_grp - V_sub[j]
            signed = np.einsum('ij,ij->i', diff, N_sub[j])
            margin = 5.0
            need = np.where((d < 22.0) & (signed > -margin) & (signed < 22.0), signed + margin, 0.0)
            hits = np.flatnonzero(need > 0.2)
            total_hits += len(hits)
            if len(hits):
                max_need = max(max_need, float(need[hits].max()))
                np.maximum.at(push, j[hits], np.clip(need[hits], 0.0, 12.0))
        print(f'  Smooth trunk/limb pass {it}: {total_hits} samples, max={max_need:.2f} mm')
        if total_hits == 0:
            break
        sp = push.copy()
        for _ in range(4):
            sp = np.maximum(push * 0.90, A_norm @ sp)
        for _ in range(10):
            sp = A_norm @ sp
        sp = np.maximum(push * 0.92, sp)
        # Protect sculpted front face/chin, hands, and breast dome with smooth C2 tapers
        face_prot = smoothstep(1455.0, 1515.0, V_sub[:, 1]) * smoothstep(25.0, 48.0, V_sub[:, 2]) * (1.0 - smoothstep(66.0, 88.0, np.abs(V_sub[:, 0])))
        body_ok = (1.0 - smoothstep(1518.0, 1545.0, V_sub[:, 1])) * (1.0 - face_prot) * (1.0 - hand_excl) * (1.0 - br_excl)
        # Allow posterior nape clearance up to 1565
        body_ok = np.maximum(body_ok, (1.0 - smoothstep(1560.0, 1585.0, V_sub[:, 1])) * smoothstep(-20.0, -50.0, V_sub[:, 2]))
        sp *= body_ok
        V_sub += N_sub * np.clip(sp, 0.0, 12.0)[:, None]
        loc_mask = (sp > 0.3).astype(np.float32)
        for _ in range(2):
            loc_mask = np.maximum(loc_mask, ((A @ loc_mask) > 0).astype(np.float32))
        sm_w = (loc_mask * (1.0 - smoothstep(1445.0, 1495.0, V_sub[:, 1])) * (1.0 - hand_excl) * (1.0 - br_excl))[:, None]
        V_sm = V_sub.copy()
        for _ in range(2):
            V_sm = 0.78 * V_sm + 0.22 * (A_norm @ V_sm)
        V_sub = V_sub * (1.0 - sm_w) + V_sm * sm_w

    # Pure low-frequency Laplacian-smoothed breast clearance (preserves crisp inframammary crease!)
    br_pts = int_pts[br_mask]
    br_allow_w = (
        smoothstep(50.0, 78.0, V_sub[:, 2])
        * smoothstep(1204.0, 1222.0, V_sub[:, 1])
        * (1.0 - smoothstep(1322.0, 1362.0, V_sub[:, 1]))
        * (1.0 - smoothstep(168.0, 192.0, np.abs(V_sub[:, 0])))
    )
    def run_breast_pass(label, soft_final=False):
        N_sub = vertex_normals(V_sub, T_v)
        tree_s = cKDTree(V_sub)
        d, j = tree_s.query(br_pts, k=1, workers=-1)
        diff = br_pts - V_sub[j]
        signed = np.einsum('ij,ij->i', diff, N_sub[j])
        need = np.where((d < 24.0) & (signed > -5.2) & (signed < 24.0), signed + 5.2, 0.0)
        hits = np.flatnonzero(need > 0.2)
        print(f'  {label}: {len(hits)} samples, max={need.max() if len(hits) else 0.0:.2f} mm')
        if len(hits) == 0:
            return False
        push_b = np.zeros(len(V_sub), dtype=np.float64)
        np.maximum.at(push_b, j[hits], np.clip(need[hits], 0.0, 15.0))
        sp_b = push_b.copy()
        for _ in range(3):
            sp_b = np.maximum(push_b * 0.94, A_norm @ sp_b)
        for _ in range(10):
            sp_b = A_norm @ sp_b
        sp_b = np.maximum(push_b * (0.96 if soft_final else 0.85), sp_b)
        if soft_final:
            for _ in range(3):
                sp_b = np.maximum(push_b * 0.98, 0.65 * sp_b + 0.35 * (A_norm @ sp_b))
        sp_b *= br_allow_w
        # Pure +Z lift + gentle outward lateral wrap (NO inward X pinch -> ZERO vertices cross X=0!)
        V_sub[:, 2] += sp_b
        V_sub[:, 0] += np.sign(V_sub[:, 0]) * np.minimum(0.30 * sp_b, 5.5) * smoothstep(88.0, 122.0, np.abs(V_sub[:, 0]))
        return True

    for bi in range(5):
        if not run_breast_pass(f'Smooth breast pass {bi}'):
            break

    # Volume- & crease-preserving Taubin smoothing across breast dome + inframammary crease (eliminates pinches!)
    chest_pol = (
        smoothstep(1192.0, 1214.0, V_sub[:, 1])
        * (1.0 - smoothstep(1325.0, 1365.0, V_sub[:, 1]))
        * smoothstep(66.0, 92.0, V_sub[:, 2])
        * (1.0 - smoothstep(155.0, 178.0, np.abs(V_sub[:, 0])))
    )[:, None]
    neck_pol = (
        smoothstep(1430.0, 1455.0, V_sub[:, 1])
        * (1.0 - smoothstep(1495.0, 1520.0, V_sub[:, 1]))
        * smoothstep(15.0, 35.0, V_sub[:, 2])
        * (1.0 - smoothstep(65.0, 88.0, np.abs(V_sub[:, 0])))
    )[:, None]
    pol_w = np.clip(chest_pol + neck_pol, 0.0, 1.0)
    V_p = V_sub.copy()
    for _ in range(8):
        V_p = V_p + 0.34 * ((A_norm @ V_p) - V_p)
        V_p = V_p - 0.35 * ((A_norm @ V_p) - V_p)
    V_sub = V_sub * (1.0 - pol_w) + V_p * pol_w
    # Final safety breast pass so minimum skin margin stays strictly >= 5.0 mm without spiky bumps
    run_breast_pass('Smooth breast safety pass', soft_final=True)

    # Seamless C2 axial +/-Z dorsal & palmar hand/wrist clearance + smooth radial wrist/palm/thumb wrap
    finger_int = int_pts[is_finger_pt]
    wrist_w = smoothstep(195.0, 215.0, np.abs(V_sub[:, 0])) * (1.0 - smoothstep(900.0, 955.0, V_sub[:, 1]))
    wpt_w = wrist_w * np.maximum(smoothstep(795.0, 835.0, V_sub[:, 1]), smoothstep(292.0, 308.0, np.abs(V_sub[:, 0])))
    if len(finger_int):
        for fi in range(3):
            N_sub = vertex_normals(V_sub, T_v)
            tree_s = cKDTree(V_sub)
            d, j = tree_s.query(finger_int, k=1, workers=-1)
            diff = finger_int - V_sub[j]
            signed = np.einsum('ij,ij->i', diff, N_sub[j])
            is_dorsal = N_sub[j, 2] < -0.25
            need = np.where(is_dorsal & (d < 12.0) & (signed > -3.2) & (signed < 12.0), signed + 3.2, 0.0)
            hits = np.flatnonzero(need > 0.15)
            print(f'  Dorsal hand/finger pass {fi}: {len(hits)} samples, max={need.max() if len(hits) else 0.0:.2f} mm')
            if len(hits) == 0:
                break
            push_f = np.zeros(len(V_sub), dtype=np.float64)
            np.maximum.at(push_f, j[hits], np.clip(need[hits], 0.0, 6.5))
            sp_f = push_f.copy()
            for _ in range(2):
                sp_f = np.maximum(push_f * 0.90, A_norm @ sp_f)
            for _ in range(4):
                sp_f = A_norm @ sp_f
            sp_f = np.maximum(push_f * 0.90, sp_f) * wrist_w * (N_sub[:, 2] < -0.25)
            V_sub[:, 2] -= np.clip(sp_f, 0.0, 6.5)

        for pi in range(3):
            N_sub = vertex_normals(V_sub, T_v)
            tree_s = cKDTree(V_sub)
            d, j = tree_s.query(finger_int, k=1, workers=-1)
            diff = finger_int - V_sub[j]
            signed = np.einsum('ij,ij->i', diff, N_sub[j])
            is_palmar = N_sub[j, 2] > 0.25
            need = np.where(is_palmar & (d < 12.0) & (signed > -3.2) & (signed < 12.0), signed + 3.2, 0.0)
            hits = np.flatnonzero(need > 0.15)
            print(f'  Palmar hand/finger pass {pi}: {len(hits)} samples, max={need.max() if len(hits) else 0.0:.2f} mm')
            if len(hits) == 0:
                break
            push_p = np.zeros(len(V_sub), dtype=np.float64)
            np.maximum.at(push_p, j[hits], np.clip(need[hits], 0.0, 7.0))
            sp_p = push_p.copy()
            for _ in range(2):
                sp_p = np.maximum(push_p * 0.90, A_norm @ sp_p)
            for _ in range(3):
                sp_p = A_norm @ sp_p
            sp_p = np.maximum(push_p * 0.90, sp_p) * wrist_w * (N_sub[:, 2] > 0.25)
            V_sub[:, 2] += np.clip(sp_p, 0.0, 7.0)

        def run_radial_wrist_pass(label):
            nonlocal V_sub
            N_sub = vertex_normals(V_sub, T_v)
            tree_s = cKDTree(V_sub)
            d, j = tree_s.query(finger_int, k=1, workers=-1)
            diff = finger_int - V_sub[j]
            signed = np.einsum('ij,ij->i', diff, N_sub[j])
            need = np.where((d < 12.0) & (signed > -3.5) & (signed < 12.0) & (wpt_w[j] > 0.05), signed + 3.5, 0.0)
            hits = np.flatnonzero(need > 0.15)
            print(f'  {label}: {len(hits)} samples, max={need.max() if len(hits) else 0.0:.2f} mm')
            if len(hits) == 0:
                return False
            push_r = np.zeros(len(V_sub), dtype=np.float64)
            np.maximum.at(push_r, j[hits], np.clip(need[hits], 0.0, 6.5))
            sp_r = push_r.copy()
            for _ in range(2):
                sp_r = np.maximum(push_r * 0.90, A_norm @ sp_r)
            for _ in range(4):
                sp_r = A_norm @ sp_r
            sp_r = np.maximum(push_r * 0.90, sp_r) * wpt_w
            V_sub += N_sub * np.clip(sp_r, 0.0, 6.5)[:, None]
            return True

        for ri in range(3):
            if not run_radial_wrist_pass(f'Radial wrist/palm/thumb pass {ri}'):
                break

        # 4-pass tangential polish across the wrist band + final radial safety pass
        wband = (
            smoothstep(195.0, 215.0, np.abs(V_sub[:, 0]))
            * smoothstep(855.0, 882.0, V_sub[:, 1])
            * (1.0 - smoothstep(930.0, 960.0, V_sub[:, 1]))
        )[:, None]
        V_wb = V_sub.copy()
        for _ in range(4):
            V_wb = 0.80 * V_wb + 0.20 * (A_norm @ V_wb)
        V_sub = V_sub * (1.0 - wband) + V_wb * wband
        run_radial_wrist_pass('Radial wrist/palm/thumb safety pass')

    # Print final sculpted hourglass ratios (exclude hands/pinky via |x| < 212!)
    w_x = float(np.abs(V_sub[(V_sub[:,1]>=1055)&(V_sub[:,1]<=1115)&(np.abs(V_sub[:,0])<170), 0]).max())
    h_x = float(np.abs(V_sub[(V_sub[:,1]>=815)&(V_sub[:,1]<=910)&(np.abs(V_sub[:,0])<212), 0]).max())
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

    # Welded smooth normals & subtle cavity AO in COLOR_0 (range [0.83, 1.00])
    N_sub = vertex_normals(V_sub, T_v)
    # Ambient occlusion proxy from local mean-curvature concavity
    N_blur = A_norm @ N_sub
    concavity = np.clip(-np.einsum('ij,ij->i', V_sub - (A_norm @ V_sub), N_sub), -0.5, 4.0)
    ao = np.clip(1.0 - 0.052 * np.maximum(concavity, 0.0), 0.83, 1.0)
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

    # Pulled-back brunette updo hair (CC-BY Elvaerwyn 50s updo) — sleek lowered crown!
    hp, huv, hf, hfuv = fit_mhclo(BASE / 'extracted/hair02_ccby/hair/elvs_50s_updo/elvs_50s_updo.mhclo', base_V_final)
    hc = hp.mean(0)
    hp[:, 0] = hc[0] + (hp[:, 0] - hc[0]) * 1.035
    hp[:, 2] = hc[2] + (hp[:, 2] - hc[2]) * 1.028 + 1.0
    # Lower tall bouffant crown smoothly so head-to-body proportions stay balanced & natural
    crown_t = np.clip((hp[:, 1] - 1695.0) / (1765.0 - 1695.0), 0.0, 1.0)
    crown_s = crown_t * crown_t * (3.0 - 2.0 * crown_t)
    hp[:, 1] -= 18.0 * crown_s
    hp[:, 0] = hc[0] + (hp[:, 0] - hc[0]) * (1.0 - 0.04 * crown_s)
    hp[:, 2] = hc[2] + (hp[:, 2] - hc[2]) * (1.0 - 0.04 * crown_s)
    pack_obj_part('VH_F_Hair_cosmetic', 'Female_Hair_PBR', hp, huv, hf, hfuv, offset_normal=1.2)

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
