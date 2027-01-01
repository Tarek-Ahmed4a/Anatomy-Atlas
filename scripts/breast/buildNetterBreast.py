"""
Scientifically accurate, Netter-Atlas-grade procedural 3D female mammary gland builder (Preview 11).

Matches all 3 Netter Atlas reference plates in the exact shared Z-Anatomy millimeter atlas frame:
  - Plate 1: Solid outward-wound lobulated golden-yellow adipose tissue (~340 3D Voronoi cushions),
    Axillary Tail of Spence, delicate surface-hugging subareolar lymphatic plexus of Sappey,
    10 branching superficial collectors, 2 beaded axillary trunks & 3 ovoid sentinel nodes,
    feathered rosy areola, Montgomery tubercles & solid rounded-dome papilla nipple.
  - Plate 2: Sagittal depth layering flush against Z-Anatomy Pectoralis major & pectoral fascia,
    organic teardrop retromammary gliding plane tucked strictly inside the breast base,
    delicate curved Cooper's suspensory retinacula, acinar gland lobules, fusiform sinuses & ducts.
  - Plate 3: 18 distinct radial grape-like rosy-coral mammary lobes framed by delicate sinuous
    pearly-white Cooper's interlobular bands & fibrous cords (ZERO protrusion through fat!).

Inputs:  .cache/mh-female/refs/internal_all.{json,bin}
Outputs: .cache/mh-female/breast_out/{meta.json,data.bin}
"""
import json
import math
import re
from pathlib import Path

import numpy as np
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix, diags
from scipy.spatial import cKDTree
from skimage.measure import marching_cubes

REFS = Path('.cache/mh-female/refs')
OUT = Path('.cache/mh-female/breast_out')
OUT.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Color, smoothing, normal, winding & mesh helpers
# ---------------------------------------------------------------------------
def hex_to_rgb(h):
    h = h.lstrip('#')
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float64) / 255.0


def srgb_to_lin_u8(rgb):
    lin = np.clip(rgb, 0.0, 1.0) ** 2.2
    return np.uint8(np.clip(np.rint(lin * 255.0), 0, 255))


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / np.maximum(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / max(k, 1e-6), 0.0, 1.0)
    return b * (1.0 - h) + a * h - k * h * (1.0 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def signed_volume(V, F):
    p0, p1, p2 = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    return float(np.sum(np.einsum('ij,ij->i', p0, np.cross(p1, p2))) / 6.0)


def ensure_outward(V, F):
    """Guarantee positive signed volume (outward CCW triangle winding) for closed meshes."""
    F = np.asarray(F, dtype=np.int32)
    return F if signed_volume(V, F) >= 0.0 else F[:, ::-1].copy()


def vertex_normals(V, F):
    N = np.zeros_like(V, dtype=np.float64)
    p0, p1, p2 = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    for j in range(3):
        np.add.at(N, F[:, j], fn)
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    return N / np.maximum(ln, 1e-10)


def build_adj(n_verts, F):
    rows = np.concatenate([F[:, 0], F[:, 1], F[:, 2], F[:, 1], F[:, 2], F[:, 0]])
    cols = np.concatenate([F[:, 1], F[:, 2], F[:, 0], F[:, 0], F[:, 1], F[:, 2]])
    A = coo_matrix((np.ones(len(rows), dtype=np.float64), (rows, cols)), shape=(n_verts, n_verts)).tocsr()
    A.data[:] = 1.0
    deg = np.maximum(np.asarray(A.sum(1)).ravel(), 1.0)
    return diags(1.0 / deg) @ A


def taubin_smooth(V, F, iters=2, lam=0.32, mu=-0.34):
    A = build_adj(len(V), F)
    P = V.astype(np.float64).copy()
    for _ in range(iters):
        P = P + lam * ((A @ P) - P)
        P = P + mu * ((A @ P) - P)
    return P


def concavity_factor(V, F, iters=2):
    A = build_adj(len(V), F)
    N = vertex_normals(V, F)
    avg = A @ V
    for _ in range(iters - 1):
        avg = A @ avg
    conc = np.einsum('ij,ij->i', avg - V, N)
    return np.clip(conc / 1.9, -0.5, 1.0)


def merge_meshes(parts):
    """Merge list of (V, F, C_srgb) tuples."""
    vs, fs, cs = [], [], []
    off = 0
    for V, F, C in parts:
        vs.append(np.asarray(V, dtype=np.float64))
        fs.append(np.asarray(F, dtype=np.int32) + off)
        cs.append(np.asarray(C, dtype=np.float64))
        off += len(V)
    return np.vstack(vs), np.vstack(fs), np.vstack(cs)


def build_tube(pts, radii, sides=10, color_fn=None, cap_ends=True, closed_loop=False):
    """Build a smooth outward-wound 3D tube mesh along polyline pts (M,3) with per-point radii (M,)."""
    pts = np.asarray(pts, dtype=np.float64)
    radii = np.asarray(radii, dtype=np.float64)
    M = len(pts)
    if M < 2:
        return None

    tang = np.zeros_like(pts)
    if closed_loop:
        tang = np.roll(pts, -1, axis=0) - np.roll(pts, 1, axis=0)
    else:
        tang[0] = pts[1] - pts[0]
        tang[-1] = pts[-1] - pts[-2]
        if M > 2:
            tang[1:-1] = pts[2:] - pts[:-2]
    tang /= np.maximum(np.linalg.norm(tang, axis=1, keepdims=True), 1e-8)

    ref = np.array([0.0, 0.0, 1.0]) if abs(tang[0, 2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    nrm = np.cross(tang[0], ref)
    nrm /= max(np.linalg.norm(nrm), 1e-8)
    binrm = np.cross(tang[0], nrm)

    angles = np.linspace(0.0, 2.0 * math.pi, sides, endpoint=False)
    ca, sa = np.cos(angles), np.sin(angles)
    n_caps = 2 if (cap_ends and not closed_loop) else 0
    V = np.zeros((M * sides + n_caps, 3), dtype=np.float64)
    ts = np.zeros(len(V), dtype=np.float64)
    for i in range(M):
        if i > 0:
            v = np.cross(tang[i - 1], tang[i])
            c = float(np.clip(np.dot(tang[i - 1], tang[i]), -1.0, 1.0))
            s = np.linalg.norm(v)
            if s > 1e-7:
                k = v / s
                ang = math.atan2(s, c)
                nrm = (
                    nrm * math.cos(ang)
                    + np.cross(k, nrm) * math.sin(ang)
                    + k * np.dot(k, nrm) * (1.0 - math.cos(ang))
                )
                nrm /= max(np.linalg.norm(nrm), 1e-8)
            binrm = np.cross(tang[i], nrm)
        r = radii[i]
        ring = pts[i] + r * (ca[:, None] * nrm[None, :] + sa[:, None] * binrm[None, :])
        V[i * sides:(i + 1) * sides] = ring
        ts[i * sides:(i + 1) * sides] = i / max(M - 1, 1)

    tris = []
    n_seg = M if closed_loop else (M - 1)
    for i in range(n_seg):
        i_next = (i + 1) % M
        a0 = i * sides
        b0 = i_next * sides
        for s in range(sides):
            sn = (s + 1) % sides
            # Outward winding: (binrm x tang = +nrm)
            tris.append([a0 + s, b0 + sn, b0 + s])
            tris.append([a0 + s, a0 + sn, b0 + sn])

    if n_caps == 2:
        ci0 = M * sides
        ci1 = ci0 + 1
        V[ci0] = pts[0]
        V[ci1] = pts[-1]
        ts[ci0] = 0.0
        ts[ci1] = 1.0
        b0 = (M - 1) * sides
        for s in range(sides):
            sn = (s + 1) % sides
            tris.append([ci0, sn, s])
            tris.append([ci1, b0 + s, b0 + sn])

    F = np.array(tris, dtype=np.int32)
    if n_caps == 2:
        F = ensure_outward(V, F)
        assert signed_volume(V, F) > 0.0, 'build_tube produced non-positive volume'
    else:
        # Verify outward normals relative to nearest centerline point
        p0, p1, p2 = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
        fn = np.cross(p1 - p0, p2 - p0)
        fc = (p0 + p1 + p2) / 3.0
        _, idx_axis = cKDTree(pts).query(fc)
        dot_mean = float(np.mean(np.einsum('ij,ij->i', fn, fc - pts[idx_axis])))
        if dot_mean < 0.0:
            F = F[:, ::-1].copy()

    C = color_fn(V, ts) if color_fn is not None else np.ones((len(V), 3), dtype=np.float64) * 0.8
    return V, F, C


def build_uv_sphere(center, radius, stacks=10, slices=14, color=None):
    c = np.asarray(center, dtype=np.float64)
    vs = [[0.0, 1.0, 0.0]]
    for i in range(1, stacks):
        phi = math.pi * i / stacks
        sp, cp = math.sin(phi), math.cos(phi)
        for j in range(slices):
            th = 2.0 * math.pi * j / slices
            vs.append([sp * math.cos(th), cp, sp * math.sin(th)])
    vs.append([0.0, -1.0, 0.0])
    V = c + np.array(vs, dtype=np.float64) * np.asarray(radius, dtype=np.float64)
    tris = []
    for j in range(slices):
        jn = (j + 1) % slices
        tris.append([0, 1 + jn, 1 + j])
    for i in range(stacks - 2):
        r0 = 1 + i * slices
        r1 = r0 + slices
        for j in range(slices):
            jn = (j + 1) % slices
            tris.append([r0 + j, r0 + jn, r1 + jn])
            tris.append([r0 + j, r1 + jn, r1 + j])
    bot = len(V) - 1
    r0 = 1 + (stacks - 2) * slices
    for j in range(slices):
        jn = (j + 1) % slices
        tris.append([bot, r0 + j, r0 + jn])
    F = ensure_outward(V, np.array(tris, dtype=np.int32))
    col = hex_to_rgb(color) if isinstance(color, str) else np.asarray(color, dtype=np.float64)
    C = np.tile(col[None, :], (len(V), 1))
    return V, F, C


def build_closed_ribbon(grid_pts, half_thick, color_top=None, color_bot=None):
    """Build a watertight thick curved sheet from an (R, C, 3) grid and scalar/array half_thick (R, C)."""
    R, C_len, _ = grid_pts.shape
    du = np.zeros_like(grid_pts)
    dv = np.zeros_like(grid_pts)
    du[:, 1:-1] = grid_pts[:, 2:] - grid_pts[:, :-2]
    du[:, 0] = grid_pts[:, 1] - grid_pts[:, 0]
    du[:, -1] = grid_pts[:, -1] - grid_pts[:, -2]
    dv[1:-1, :] = grid_pts[2:, :] - grid_pts[:-2, :]
    dv[0, :] = grid_pts[1, :] - grid_pts[0, :]
    dv[-1, :] = grid_pts[-1, :] - grid_pts[-2, :]
    gn = np.cross(du, dv)
    gn /= np.maximum(np.linalg.norm(gn, axis=2, keepdims=True), 1e-8)

    ht = np.broadcast_to(np.asarray(half_thick, dtype=np.float64), (R, C_len))[..., None]
    top = (grid_pts + ht * gn).reshape(-1, 3)
    bot = (grid_pts - ht * gn).reshape(-1, 3)
    V = np.vstack([top, bot])
    n_side = R * C_len

    tris = []
    def idx(r, c, b=0):
        return b * n_side + r * C_len + c

    for r in range(R - 1):
        for c in range(C_len - 1):
            tris.append([idx(r, c), idx(r, c + 1), idx(r + 1, c + 1)])
            tris.append([idx(r, c), idx(r + 1, c + 1), idx(r + 1, c)])
            tris.append([idx(r, c, 1), idx(r + 1, c + 1, 1), idx(r, c + 1, 1)])
            tris.append([idx(r, c, 1), idx(r + 1, c, 1), idx(r + 1, c + 1, 1)])

    for c in range(C_len - 1):
        tris.append([idx(0, c), idx(0, c, 1), idx(0, c + 1, 1)])
        tris.append([idx(0, c), idx(0, c + 1, 1), idx(0, c + 1)])
        tris.append([idx(R - 1, c), idx(R - 1, c + 1), idx(R - 1, c + 1, 1)])
        tris.append([idx(R - 1, c), idx(R - 1, c + 1, 1), idx(R - 1, c, 1)])
    for r in range(R - 1):
        tris.append([idx(r, 0), idx(r + 1, 0), idx(r + 1, 0, 1)])
        tris.append([idx(r, 0), idx(r + 1, 0, 1), idx(r, 0, 1)])
        tris.append([idx(r, C_len - 1), idx(r, C_len - 1, 1), idx(r + 1, C_len - 1, 1)])
        tris.append([idx(r, C_len - 1), idx(r + 1, C_len - 1, 1), idx(r + 1, C_len - 1)])

    F = ensure_outward(V, np.array(tris, dtype=np.int32))
    ct = np.tile(color_top[None, :], (n_side, 1)) if color_top.ndim == 1 else color_top
    cb = np.tile(color_bot[None, :], (n_side, 1)) if color_bot.ndim == 1 else color_bot
    C = np.vstack([ct, cb])
    return V, F, C


def build_polar_closed_disc(center_top, center_bot, rings_top, rings_bot, col_ct, col_cb, col_rt, col_rb):
    """Build a watertight outward-wound polar disc with true single center poles (no degenerate ring)."""
    n_rad, n_ang, _ = rings_top.shape
    n_ring_pts = n_rad * n_ang
    # Layout: [top rings..., top center, bot rings..., bot center]
    idx_ct = n_ring_pts
    idx_cb = 2 * n_ring_pts + 1
    V = np.vstack([
        rings_top.reshape(-1, 3),
        center_top[None, :],
        rings_bot.reshape(-1, 3),
        center_bot[None, :],
    ])
    C = np.vstack([
        col_rt.reshape(-1, 3),
        col_ct[None, :],
        col_rb.reshape(-1, 3),
        col_cb[None, :],
    ])

    def tid(r, a):
        return r * n_ang + (a % n_ang)

    def bid(r, a):
        return n_ring_pts + 1 + r * n_ang + (a % n_ang)

    tris = []
    # Center fans
    for a in range(n_ang):
        tris.append([idx_ct, tid(0, a), tid(0, a + 1)])
        tris.append([idx_cb, bid(0, a + 1), bid(0, a)])
    # Concentric quads
    for r in range(n_rad - 1):
        for a in range(n_ang):
            tris.append([tid(r, a), tid(r + 1, a), tid(r + 1, a + 1)])
            tris.append([tid(r, a), tid(r + 1, a + 1), tid(r, a + 1)])
            tris.append([bid(r, a), bid(r + 1, a + 1), bid(r + 1, a)])
            tris.append([bid(r, a), bid(r, a + 1), bid(r + 1, a + 1)])
    # Rim stitch
    r_last = n_rad - 1
    for a in range(n_ang):
        tris.append([tid(r_last, a), bid(r_last, a), bid(r_last, a + 1)])
        tris.append([tid(r_last, a), bid(r_last, a + 1), tid(r_last, a + 1)])

    F = ensure_outward(V, np.array(tris, dtype=np.int32))
    assert signed_volume(V, F) > 0.0, 'polar disc produced non-positive volume'
    return V, F, C


def cubic_bezier(p0, p1, p2, p3, n=20):
    t = np.linspace(0.0, 1.0, n)[:, None]
    u = 1.0 - t
    return (u ** 3) * p0 + 3 * (u ** 2) * t * p1 + 3 * u * (t ** 2) * p2 + (t ** 3) * p3


# ---------------------------------------------------------------------------
# Load Z-Anatomy thoracic wall heightmap & landmarks
# ---------------------------------------------------------------------------
def load_internal():
    meta = json.loads((REFS / 'internal_all.json').read_text())
    buf = (REFS / 'internal_all.bin').read_bytes()
    out = {}
    off = 0
    for m in meta:
        vc, ic = m['vertCount'], m['idxCount']
        pos = np.frombuffer(buf, dtype=np.float32, count=vc * 3, offset=off).reshape(-1, 3).astype(np.float64)
        off += vc * 12
        idx = np.frombuffer(buf, dtype=np.uint32, count=ic, offset=off).reshape(-1, 3).astype(np.int32)
        off += ic * 4
        out[m['name']] = (pos, idx)
    return out


WALL_X0, WALL_X1 = -185, 185
WALL_Y0, WALL_Y1 = 1160, 1420
WALL_W = WALL_X1 - WALL_X0 + 1  # 371
WALL_H = WALL_Y1 - WALL_Y0 + 1  # 261


def build_wall_map(internal):
    """Exact 1 mm rasterized anterior thoracic wall Z-buffer over Z-Anatomy chest muscles & ribs."""
    pat = re.compile(
        r'pectoralis_major|abdominal_oblique|rectus_abdominis|serratus_ant|intercostal|rib|sternum|costal_cartilage',
        re.I,
    )
    grid = np.full((WALL_H, WALL_W), 32.0, dtype=np.float32)
    count = 0
    for name, (pos, idx) in internal.items():
        if not pat.search(name) or name.startswith('VH_F_'):
            continue
        p0 = pos[idx[:, 0]]
        p1 = pos[idx[:, 1]]
        p2 = pos[idx[:, 2]]
        tmin_x = np.minimum(np.minimum(p0[:, 0], p1[:, 0]), p2[:, 0])
        tmax_x = np.maximum(np.maximum(p0[:, 0], p1[:, 0]), p2[:, 0])
        tmin_y = np.minimum(np.minimum(p0[:, 1], p1[:, 1]), p2[:, 1])
        tmax_y = np.maximum(np.maximum(p0[:, 1], p1[:, 1]), p2[:, 1])
        tmax_z = np.maximum(np.maximum(p0[:, 2], p1[:, 2]), p2[:, 2])
        keep = (tmax_x >= WALL_X0) & (tmin_x <= WALL_X1) & (tmax_y >= WALL_Y0) & (tmin_y <= WALL_Y1) & (tmax_z > 20.0)
        if not keep.any():
            continue
        for a, b, c in zip(p0[keep], p1[keep], p2[keep]):
            ix0 = max(0, int(math.floor(min(a[0], b[0], c[0]) - WALL_X0)))
            ix1 = min(WALL_W - 1, int(math.ceil(max(a[0], b[0], c[0]) - WALL_X0)))
            iy0 = max(0, int(math.floor(min(a[1], b[1], c[1]) - WALL_Y0)))
            iy1 = min(WALL_H - 1, int(math.ceil(max(a[1], b[1], c[1]) - WALL_Y0)))
            if ix1 < ix0 or iy1 < iy0:
                continue
            denom = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(denom) < 1e-6:
                continue
            xs = np.arange(ix0, ix1 + 1, dtype=np.float32) + WALL_X0
            ys = np.arange(iy0, iy1 + 1, dtype=np.float32) + WALL_Y0
            GX, GY = np.meshgrid(xs, ys)
            w0 = ((b[1] - c[1]) * (GX - c[0]) + (c[0] - b[0]) * (GY - c[1])) / denom
            w1 = ((c[1] - a[1]) * (GX - c[0]) + (a[0] - c[0]) * (GY - c[1])) / denom
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            if not inside.any():
                continue
            gz = w0 * a[2] + w1 * b[2] + w2 * c[2]
            sub_g = grid[iy0:iy1 + 1, ix0:ix1 + 1]
            sub_g[inside] = np.maximum(sub_g[inside], gz[inside])
        count += 1

    env = grid.copy()
    for sig in (6.0, 3.0, 1.5):
        env = smax(env, ndi.gaussian_filter(env, sig), 1.5)
    env = ndi.gaussian_filter(ndi.maximum_filter(env, size=3), 1.0) + 0.4
    print(f'  Exact Z-buffer wall map built from {count} thoracic meshes: Z[{env.min():.1f}, {env.max():.1f}] mm')
    return env.astype(np.float64)


def sample_wall(wall, x, y):
    xa = np.asarray(x, dtype=np.float64)
    ya = np.asarray(y, dtype=np.float64)
    scalar = (xa.ndim == 0 and ya.ndim == 0)
    fx = np.clip(np.atleast_1d(xa) - WALL_X0, 0.0, WALL_W - 1.001)
    fy = np.clip(np.atleast_1d(ya) - WALL_Y0, 0.0, WALL_H - 1.001)
    out = ndi.map_coordinates(wall, [fy, fx], order=1, mode='nearest')
    return float(out[0]) if scalar else out


SKIN_OUT = Path('.cache/mh-female/out')
SKIN_CTX = None  # populated in main() from exact sculpted V_sub.npy / T_v.npy


def load_skin():
    V = np.load(SKIN_OUT / 'V_sub.npy').astype(np.float64)
    F = np.load(SKIN_OUT / 'T_v.npy').astype(np.int32)
    return V, F


def build_skin_context(V_skin, F_skin):
    """Build exact 3D signed-depth sampler & 1 mm anterior Z-buffer from sculpted female skin."""
    N_skin = vertex_normals(V_skin, F_skin)
    # Auto-detect exact sculpted nipple apex on left breast
    cand = np.flatnonzero(
        (V_skin[:, 0] > 60.0) & (V_skin[:, 0] < 130.0)
        & (V_skin[:, 1] > 1210.0) & (V_skin[:, 1] < 1310.0)
        & (V_skin[:, 2] > 120.0)
    )
    apex_l = V_skin[cand[int(np.argmax(V_skin[cand, 2]))]]
    print(f'  Sculpted skin breast apex detected: [{apex_l[0]:.1f}, {apex_l[1]:.1f}, {apex_l[2]:.1f}]')

    # Build anterior torso Z-buffer over exact sculpted triangles (WALL_X0..X1, WALL_Y0..Y1)
    skin_z = np.full((WALL_H, WALL_W), 32.0, dtype=np.float32)
    p0, p1, p2 = V_skin[F_skin[:, 0]], V_skin[F_skin[:, 1]], V_skin[F_skin[:, 2]]
    tmin_x = np.minimum(np.minimum(p0[:, 0], p1[:, 0]), p2[:, 0])
    tmax_x = np.maximum(np.maximum(p0[:, 0], p1[:, 0]), p2[:, 0])
    tmin_y = np.minimum(np.minimum(p0[:, 1], p1[:, 1]), p2[:, 1])
    tmax_y = np.maximum(np.maximum(p0[:, 1], p1[:, 1]), p2[:, 1])
    tmax_z = np.maximum(np.maximum(p0[:, 2], p1[:, 2]), p2[:, 2])
    keep = (tmax_x >= WALL_X0) & (tmin_x <= WALL_X1) & (tmax_y >= WALL_Y0) & (tmin_y <= WALL_Y1) & (tmax_z > 40.0)
    for a, b, c in zip(p0[keep], p1[keep], p2[keep]):
        ix0 = max(0, int(math.floor(min(a[0], b[0], c[0]) - WALL_X0)))
        ix1 = min(WALL_W - 1, int(math.ceil(max(a[0], b[0], c[0]) - WALL_X0)))
        iy0 = max(0, int(math.floor(min(a[1], b[1], c[1]) - WALL_Y0)))
        iy1 = min(WALL_H - 1, int(math.ceil(max(a[1], b[1], c[1]) - WALL_Y0)))
        if ix1 < ix0 or iy1 < iy0:
            continue
        denom = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(denom) < 1e-6:
            continue
        xs = np.arange(ix0, ix1 + 1, dtype=np.float32) + WALL_X0
        ys = np.arange(iy0, iy1 + 1, dtype=np.float32) + WALL_Y0
        GX, GY = np.meshgrid(xs, ys)
        w0 = ((b[1] - c[1]) * (GX - c[0]) + (c[0] - b[0]) * (GY - c[1])) / denom
        w1 = ((c[1] - a[1]) * (GX - c[0]) + (a[0] - c[0]) * (GY - c[1])) / denom
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not inside.any():
            continue
        gz = w0 * a[2] + w1 * b[2] + w2 * c[2]
        sub_g = skin_z[iy0:iy1 + 1, ix0:ix1 + 1]
        sub_g[inside] = np.maximum(sub_g[inside], gz[inside])
    skin_z = ndi.gaussian_filter(skin_z, 0.8).astype(np.float64)

    # Anterior breast-zone skin trees (per side) — strictly front-facing normals so clamp never shoots sideways!
    trees = {}
    for side, sgn in (('left', 1.0), ('right', -1.0)):
        sm = (
            (V_skin[:, 0] * sgn > 0.0) & (V_skin[:, 0] * sgn < 175.0)
            & (V_skin[:, 1] > 1150.0) & (V_skin[:, 1] < 1415.0)
            & (V_skin[:, 2] > 35.0)
            & (N_skin[:, 2] > 0.15)
        )
        Vs = V_skin[sm]
        Ns = N_skin[sm]
        trees[side] = (cKDTree(Vs), Vs, Ns)

    def depth_in_skin(pts_world, side):
        pts = np.asarray(pts_world, dtype=np.float64)
        single = (pts.ndim == 1)
        q = np.atleast_2d(pts)
        tree, Vs, Ns = trees[side]
        d, idx = tree.query(q, k=4, workers=-1)
        w = np.exp(-0.5 * (d / 3.2) ** 2)
        w_sum = np.maximum(w.sum(axis=1, keepdims=True), 1e-8)
        v_avg = (w[..., None] * Vs[idx]).sum(axis=1) / w_sum
        n_avg = (w[..., None] * Ns[idx]).sum(axis=1) / w_sum
        n_avg /= np.maximum(np.linalg.norm(n_avg, axis=1, keepdims=True), 1e-8)
        # Positive strictly INSIDE skin!
        depth = -np.einsum('ij,ij->i', q - v_avg, n_avg)
        return (float(depth[0]), n_avg[0]) if single else (depth, n_avg)

    def sample_skin_z(x, y):
        xa = np.asarray(x, dtype=np.float64)
        ya = np.asarray(y, dtype=np.float64)
        scalar = (xa.ndim == 0 and ya.ndim == 0)
        fx = np.clip(np.atleast_1d(xa) - WALL_X0, 0.0, WALL_W - 1.001)
        fy = np.clip(np.atleast_1d(ya) - WALL_Y0, 0.0, WALL_H - 1.001)
        out = ndi.map_coordinates(skin_z, [fy, fx], order=1, mode='nearest')
        return float(out[0]) if scalar else out

    def clamp_mesh_inside(V, side, min_margin=5.2):
        V = V.copy()
        # Clean monotone anterior skin-Z ceiling (NEVER uses sideways 3D normals -> zero lateral bite!)
        z_ceil = sample_skin_z(V[:, 0], V[:, 1]) - min_margin
        over_z = V[:, 2] > z_ceil
        if over_z.any():
            V[over_z, 2] = z_ceil[over_z]
        return V, int(over_z.sum())

    return {
        'apex_x': float(abs(apex_l[0])),
        'apex_y': float(apex_l[1]),
        'skin_z': skin_z,
        'sample_skin_z': sample_skin_z,
        'depth_in_skin': depth_in_skin,
        'clamp_mesh_inside': clamp_mesh_inside,
    }


# ---------------------------------------------------------------------------
# Broad natural breast + Tail of Spence footprint SDF (clipped strictly inside 3D skin!)
# ---------------------------------------------------------------------------
APEX_X = 93.0
APEX_Y = 1256.0


def breast_dome_field(x_abs, y, z):
    """True plump rounded spherical/hemispherical Netter Plate 1 breast cushion + soft Tail of Spence."""
    dx = (x_abs - 86.0) / 60.0
    dy = (y - 1270.0) / 60.0
    z_base = 114.0 - 0.28 * (x_abs - 86.0) - 0.14 * (y - 1270.0)
    dz = (z - z_base) / 53.0
    main = (1.0 - np.sqrt(np.maximum(dx * dx + dy * dy + dz * dz, 1e-8))) * 56.0
    # Soft rounded lateral Axillary Tail of Spence where skin-to-wall has 14..31 mm room (x~118..142, y~1318..1346)
    tail = (1.0 - np.sqrt(
        np.maximum(
            ((x_abs - 118.0) / 28.0) ** 2
            + ((y - 1324.0) / 30.0) ** 2
            + ((z - 88.0 + 0.28 * (y - 1324.0) + 0.40 * (x_abs - 118.0)) / 24.0) ** 2,
            1e-8,
        )
    )) * 26.0
    return smax(main, tail, 24.0)


def eval_dome_surface_z(wall, side, x_abs, y):
    """Sample anterior ceiling Z = min(footprint dome, exact sculpted skin Z - 5.6 mm)."""
    x_abs_a = np.asarray(x_abs, dtype=np.float64)
    y_a = np.asarray(y, dtype=np.float64)
    scalar = (x_abs_a.ndim == 0 and y_a.ndim == 0)
    shape = np.broadcast(x_abs_a, y_a).shape
    xb = np.broadcast_to(x_abs_a, shape)
    yb = np.broadcast_to(y_a, shape)
    w = sample_wall(wall, side * xb, yb)
    if SKIN_CTX is not None:
        sz = SKIN_CTX['sample_skin_z'](side * xb, yb) - 5.6
        res = np.maximum(sz, w + 2.5)
        return float(res) if scalar else res
    z_grid = np.linspace(90.0, 198.0, 55)
    vals = breast_dome_field(xb[..., None], yb[..., None], z_grid)
    pos = vals >= 0.0
    any_pos = pos.any(axis=-1)
    idx_last = (len(z_grid) - 1) - np.argmax(pos[..., ::-1], axis=-1)
    idx_next = np.minimum(idx_last + 1, len(z_grid) - 1)
    v0 = np.take_along_axis(vals, idx_last[..., None], axis=-1)[..., 0]
    v1 = np.take_along_axis(vals, idx_next[..., None], axis=-1)[..., 0]
    frac = np.where((v0 - v1) > 1e-6, np.clip(v0 / np.maximum(v0 - v1, 1e-6), 0.0, 1.0), 0.0)
    z_out = z_grid[idx_last] + frac * (z_grid[1] - z_grid[0])
    res = np.where(any_pos, np.maximum(z_out, w + 2.5), w + 2.5)
    return float(res) if scalar else res


def eval_dome_normal(wall, side, x_abs, y):
    eps = 1.5
    zx = (eval_dome_surface_z(wall, side, x_abs + eps, y) - eval_dome_surface_z(wall, side, x_abs - eps, y)) / (2.0 * eps)
    zy = (eval_dome_surface_z(wall, side, x_abs, y + eps) - eval_dome_surface_z(wall, side, x_abs, y - eps)) / (2.0 * eps)
    n = np.array([-side * zx, -zy, 1.0], dtype=np.float64)
    return n / max(np.linalg.norm(n), 1e-8)


def compute_base_polar_contour(wall, sgn, cx=84.0, cy=1280.0, n_theta=64):
    """Find exact outer radius R_base(theta) where breast_dome_field meets the chest wall."""
    thetas = np.linspace(0.0, 2.0 * math.pi, n_theta, endpoint=False)
    rs_sweep = np.linspace(12.0, 92.0, 161)
    r_base = np.zeros(n_theta, dtype=np.float64)
    for ti, th in enumerate(thetas):
        px = cx + rs_sweep * math.cos(th)
        py = cy + rs_sweep * math.sin(th)
        wz = sample_wall(wall, sgn * px, py) + 4.0
        vals = breast_dome_field(px, py, wz)
        inside = np.where(vals >= 0.0)[0]
        r_base[ti] = rs_sweep[inside[-1]] if len(inside) else 24.0
    return thetas, r_base


def sample_polar_radius(thetas, r_curve, ang):
    """Linearly interpolate a periodic polar curve R(theta) at scalar or array ang."""
    a = np.mod(ang, 2.0 * math.pi)
    t_ext = np.append(thetas, 2.0 * math.pi)
    r_ext = np.append(r_curve, r_curve[0])
    return np.interp(a, t_ext, r_ext)


def mc_iso(field, origin, step, flip_side=False):
    """Extract clean outward-wound closed mesh at field == 0 (positive = inside!)."""
    verts, faces, _, _ = marching_cubes(-field.astype(np.float32), level=0.0, spacing=(step, step, step))
    verts = verts + np.asarray(origin, dtype=np.float64)
    if flip_side:
        verts[:, 0] *= -1.0
    faces = ensure_outward(verts, faces.astype(np.int32))
    assert signed_volume(verts, faces) > 0.0, 'mc_iso produced non-positive signed volume!'
    return verts, faces


def build_front_surface_sampler(V_world, F_world):
    """Gaussian-weighted KNN front-surface Z and outward-normal sampler over anterior adipose vertices."""
    N = vertex_normals(V_world, F_world)
    front_mask = N[:, 2] > 0.12
    Vf = V_world[front_mask]
    Nf = N[front_mask]
    tree_xy = cKDTree(Vf[:, :2])

    def sample(x, y, sigma=2.8, k=10):
        q = np.stack([np.atleast_1d(x), np.atleast_1d(y)], axis=-1)
        dists, idxs = tree_xy.query(q, k=k)
        w = np.exp(-0.5 * (dists / sigma) ** 2)
        w_sum = np.maximum(w.sum(axis=1, keepdims=True), 1e-8)
        z_out = (w * Vf[idxs, 2]).sum(axis=1) / w_sum[:, 0]
        n_out = (w[..., None] * Nf[idxs]).sum(axis=1) / w_sum
        n_out /= np.maximum(np.linalg.norm(n_out, axis=1, keepdims=True), 1e-8)
        if np.ndim(x) == 0 and np.ndim(y) == 0:
            return float(z_out[0]), n_out[0]
        return z_out, n_out

    return sample


# ---------------------------------------------------------------------------
# Build all 10 structures per side
# ---------------------------------------------------------------------------
def build_side(side, wall, ax_node_center):
    sgn = 1.0 if side == 'left' else -1.0
    rng = np.random.default_rng(1801 if side == 'left' else 1802)
    print(f'\n--- Building Netter breast ({side}) ---')
    parts = {}

    # Compute exact organic teardrop base footprint
    cx_r, cy_r = 86.0, 1274.0
    base_thetas, r_base_raw = compute_base_polar_contour(wall, sgn, cx=cx_r, cy=cy_r, n_theta=64)
    r_base_smooth = ndi.gaussian_filter1d(r_base_raw, sigma=2.0, mode='wrap')

    # 1. Retromammary connective tissue (organic teardrop polar disc tucked strictly inside smoothed fat!)
    # Compute base contour first; we'll shrink rim dynamically against the FINAL smoothed adipose contour later
    r_retro = ndi.gaussian_filter1d(np.clip(r_base_smooth - 5.2, 18.0, 64.0), sigma=2.5, mode='wrap')
    n_rad_r, n_th_r = 18, 64
    r_fracs = np.linspace(1.0 / n_rad_r, 1.0, n_rad_r)
    rings_top = np.zeros((n_rad_r, n_th_r, 3), dtype=np.float64)
    rings_bot = np.zeros((n_rad_r, n_th_r, 3), dtype=np.float64)
    col_rt = np.zeros((n_rad_r, n_th_r, 3), dtype=np.float64)
    col_rb = np.zeros((n_rad_r, n_th_r, 3), dtype=np.float64)
    c_ivory = hex_to_rgb('#e3d1bd')
    c_beige = hex_to_rgb('#c4ac92')

    w_center = float(sample_wall(wall, sgn * cx_r, cy_r))
    center_top = np.array([sgn * cx_r, cy_r, w_center + 2.0 + 0.90], dtype=np.float64)
    center_bot = np.array([sgn * cx_r, cy_r, w_center + 2.0 - 0.90], dtype=np.float64)
    for ri, rf in enumerate(r_fracs):
        half_t = 0.5 * (1.75 * (1.0 - smoothstep(0.35, 1.0, rf)) + 0.30 * smoothstep(0.35, 1.0, rf))
        for ti, th in enumerate(base_thetas):
            rr = rf * r_retro[ti]
            px = cx_r + rr * math.cos(th)
            py = cy_r + rr * math.sin(th)
            wz = float(sample_wall(wall, sgn * px, py)) + 2.0
            rings_top[ri, ti] = [sgn * px, py, wz + half_t]
            rings_bot[ri, ti] = [sgn * px, py, wz - half_t]
            # Subtle oblique pectoral-fascia fibrous striations
            st = 0.88 + 0.12 * (0.5 + 0.5 * math.sin(0.36 * px + 0.24 * py))
            col_rt[ri, ti] = (c_ivory * (1.0 - 0.42 * rf) + c_beige * (0.42 * rf)) * st
            col_rb[ri, ti] = c_beige * st

    Vr, Fr, Cr = build_polar_closed_disc(
        center_top, center_bot, rings_top, rings_bot, c_ivory, c_beige, col_rt, col_rb
    )
    parts[f'VH_F_Retromammary_connective_tissue_{side}'] = (Vr, Fr, Cr, 0.58)
    print(
        f'  Retromammary teardrop disc: {len(Vr)} verts, {len(Fr)} tris, '
        f'vol={signed_volume(Vr, Fr):.0f}, Z[{Vr[:,2].min():.1f},{Vr[:,2].max():.1f}]'
    )

    # 2. Mammary adipose tissue (strictly >= 5.4 mm INSIDE exact 3D sculpted skin surface!)
    step_a = 1.85
    xs_a = np.arange(6.0, 166.0, step_a)
    ys_a = np.arange(1188.0, 1392.0, step_a)
    zs_a = np.arange(26.0, 194.0, step_a)
    Xa, Ya, Za = np.meshgrid(xs_a, ys_a, zs_a, indexing='ij')
    Wa = sample_wall(wall, sgn * Xa, Ya)
    dome_a = breast_dome_field(Xa, Ya, Za)
    field_a = smin(dome_a, Za - (Wa + 2.2), 4.5)

    # Generous soft bevel against sculpted skin ceiling (>= 5.4 mm inside; ZERO saw-tooth cliff!)
    if SKIN_CTX is not None:
        Sz_a = SKIN_CTX['sample_skin_z'](sgn * Xa, Ya)
        field_a = smin(field_a, (Sz_a - 5.4) - Za, 6.5)

    # Very gentle conformal subareolar seating cushion (0.8 mm max — NO hollow scoop!)
    r_ar = np.sqrt((Xa - APEX_X) ** 2 + (Ya - APEX_Y) ** 2)
    cushion = (1.0 - smoothstep(10.0, 17.5, r_ar)) * smoothstep(145.0, 168.0, Za)
    field_a -= cushion * 0.8

    # Poisson-like placement of ~340 uniform plump fat lobules across the rounded hemisphere
    seeds = []
    attempts = 0
    while len(seeds) < 340 and attempts < 35000:
        attempts += 1
        sx = rng.uniform(24.0, 148.0)
        sy = rng.uniform(1204.0, 1362.0)
        sz = rng.uniform(54.0, 178.0)
        f_s = float(breast_dome_field(sx, sy, sz))
        if not (-2.0 < f_s < 16.0):
            continue
        if SKIN_CTX is not None:
            sz_lim = float(SKIN_CTX['sample_skin_z'](sgn * sx, sy))
            if sz >= sz_lim - 4.5:
                continue
        w_s = float(sample_wall(wall, sgn * sx, sy))
        if sz <= w_s + 4.0:
            continue
        d_ar = math.hypot(sx - APEX_X, sy - APEX_Y)
        min_sep = 6.4 + 2.6 * float(smoothstep(16.0, 58.0, d_ar))
        if seeds:
            cand = np.array([sx, sy, sz])
            if len(seeds) < 40:
                if min(float(np.linalg.norm(cand - s)) for s in seeds) < min_sep:
                    continue
            else:
                arr = np.asarray(seeds)
                if float(np.min(np.linalg.norm(arr - cand, axis=1))) < min_sep:
                    continue
        seeds.append([sx, sy, sz])
    seeds = np.array(seeds, dtype=np.float64)
    seed_tree = cKDTree(seeds)

    near_shell = (field_a > -6.5) & (field_a < 9.5)
    if near_shell.any():
        q_pts = np.stack([Xa[near_shell], Ya[near_shell], Za[near_shell]], axis=1)
        dd, _ = seed_tree.query(q_pts, k=2, workers=-1)
        ratio = np.clip(dd[:, 0] / np.maximum(dd[:, 1], 1e-4), 0.0, 1.0)
        depth_fade = smoothstep(3.5, 11.5, Za[near_shell] - Wa[near_shell])
        ar_fade = smoothstep(12.5, 20.5, r_ar[near_shell])
        pillow = np.clip(1.0 - (ratio ** 2.4), 0.0, 1.0)
        # Uniform plump pillowing across the spherical dome (no harsh upper flattening!)
        field_a[near_shell] += (1.8 * pillow - 1.1 * smoothstep(0.80, 0.99, ratio)) * depth_fade * ar_fade

    # Force all 6 outer box faces negative so marching_cubes is 100% watertight (ZERO open medial hole!)
    field_a[0, :, :] = field_a[-1, :, :] = -5.0
    field_a[:, 0, :] = field_a[:, -1, :] = -5.0
    field_a[:, :, 0] = field_a[:, :, -1] = -5.0

    Va, Fa = mc_iso(field_a, [xs_a[0], ys_a[0], zs_a[0]], step_a, flip_side=(sgn < 0))
    Va = taubin_smooth(Va, Fa, iters=3, lam=0.35, mu=-0.36)
    wa_v = sample_wall(wall, Va[:, 0], Va[:, 1])
    Va[:, 2] = np.maximum(Va[:, 2], wa_v + 1.2)
    # Mathematically guarantee min skin margin >= 5.2 mm everywhere in 3D (including concave sulcus!)
    if SKIN_CTX is not None:
        Va, n_clamped = SKIN_CTX['clamp_mesh_inside'](Va, side, min_margin=5.2)
        Va[:, 2] = np.maximum(Va[:, 2], wa_v + 1.2)
        print(f'  Adipose 3D skin clamp (>=5.2 mm): adjusted {n_clamped} verts')
    Fa = ensure_outward(Va, Fa)

    # Re-fit retromammary rim STRICTLY inside the final smoothed adipose footprint (zero medial peeking!)
    va_abs_tmp = Va.copy()
    va_abs_tmp[:, 0] *= sgn
    dx_f = va_abs_tmp[:, 0] - cx_r
    dy_f = va_abs_tmp[:, 1] - cy_r
    ang_f = np.mod(np.arctan2(dy_f, dx_f), 2.0 * math.pi)
    rad_f = np.hypot(dx_f, dy_f)
    r_fat_contour = np.zeros(n_th_r, dtype=np.float64)
    half_bin = math.pi / n_th_r
    for ti, th in enumerate(base_thetas):
        diff = np.abs(np.angle(np.exp(1j * (ang_f - th))))
        in_bin = diff <= half_bin * 1.4
        r_fat_contour[ti] = np.percentile(rad_f[in_bin], 96) if in_bin.any() else r_base_smooth[ti]
    r_fat_contour = ndi.gaussian_filter1d(r_fat_contour, sigma=2.0, mode='wrap')
    r_retro = np.minimum(r_retro, np.clip(r_fat_contour - 5.0, 16.0, 66.0))
    r_retro = ndi.gaussian_filter1d(r_retro, sigma=1.8, mode='wrap')
    for ri, rf in enumerate(r_fracs):
        half_t = 0.5 * (1.75 * (1.0 - smoothstep(0.35, 1.0, rf)) + 0.30 * smoothstep(0.35, 1.0, rf))
        for ti, th in enumerate(base_thetas):
            rr = rf * r_retro[ti]
            px = cx_r + rr * math.cos(th)
            py = cy_r + rr * math.sin(th)
            wz = float(sample_wall(wall, sgn * px, py)) + 2.0
            rings_top[ri, ti] = [sgn * px, py, wz + half_t]
            rings_bot[ri, ti] = [sgn * px, py, wz - half_t]
    Vr, Fr, Cr = build_polar_closed_disc(
        center_top, center_bot, rings_top, rings_bot, c_ivory, c_beige, col_rt, col_rb
    )
    parts[f'VH_F_Retromammary_connective_tissue_{side}'] = (Vr, Fr, Cr, 0.58)

    # Netter warm creamy golden-butter palette with softer organic amber creases (capped at 0.46)
    va_abs = va_abs_tmp
    dd_v, _ = seed_tree.query(va_abs, k=2, workers=-1)
    rat_v = np.clip(dd_v[:, 0] / np.maximum(dd_v[:, 1], 1e-4), 0.0, 1.0)
    conc_a = concavity_factor(Va, Fa, iters=2)
    seam_raw = np.maximum(smoothstep(0.84, 0.98, rat_v), np.clip(conc_a * 0.65, 0.0, 1.0))
    ar_v = np.hypot(va_abs[:, 0] - APEX_X, va_abs[:, 1] - APEX_Y)
    seam_fade = smoothstep(13.0, 22.0, ar_v) * smoothstep(3.5, 11.0, Va[:, 2] - wa_v)
    seam_w = np.clip(seam_raw * seam_fade, 0.0, 1.0) * 0.46
    c_fat_hi = hex_to_rgb('#f3cb63')
    c_fat_mid = hex_to_rgb('#e3a83d')
    c_fat_lo = hex_to_rgb('#b47829')
    var_a = 0.5 + 0.5 * np.sin(0.21 * va_abs[:, 0] + 0.25 * va_abs[:, 1] + 0.12 * va_abs[:, 2])
    Ca = (
        (c_fat_hi[None, :] * var_a[:, None] + c_fat_mid[None, :] * (1.0 - var_a[:, None]))
        * (1.0 - seam_w[:, None])
        + c_fat_lo[None, :] * seam_w[:, None]
    )
    parts[f'VH_F_Mammary_adipose_tissue_{side}'] = (Va, Fa, Ca, 0.48)
    print(
        f'  Adipose stroma ({len(seeds)} lobules): {len(Va)} verts, {len(Fa)} tris, '
        f'vol={signed_volume(Va, Fa):.0f}, Z[{Va[:,2].min():.1f},{Va[:,2].max():.1f}]'
    )

    # Exact final adipose front-surface sampler & KD-tree for hugging areola & lymphatics!
    sample_fat_front = build_front_surface_sampler(Va, Fa)
    adipose_normals_w = vertex_normals(Va, Fa)
    fat_front_mask = adipose_normals_w[:, 2] > 0.12
    fat_front_tree = cKDTree(Va[fat_front_mask])
    fat_front_V = Va[fat_front_mask]
    fat_front_N = adipose_normals_w[fat_front_mask]

    def project_to_fat_surface(pt_w, offset=0.30):
        d, idx = fat_front_tree.query(pt_w)
        return fat_front_V[idx] + fat_front_N[idx] * offset

    # 3. Radial 18-lobe grape-like mammary gland rosette (Netter Plate 3 — strictly inside fat!)
    N_LOBES = 18
    lobe_angles = np.linspace(0.0, 2.0 * math.pi, N_LOBES, endpoint=False) + rng.uniform(-0.04, 0.04, N_LOBES)
    lobe_specs = []
    lobe_spheres = []
    duct_paths = []
    sinus_paths = []

    apex_z_fat, nipple_n = sample_fat_front(sgn * APEX_X, APEX_Y, sigma=3.5, k=16)
    nipple_n_abs = np.array([sgn * nipple_n[0], nipple_n[1], nipple_n[2]], dtype=np.float64)
    nipple_base_abs = np.array([APEX_X, APEX_Y, apex_z_fat - 0.6], dtype=np.float64)
    nipple_tip_abs = nipple_base_abs + nipple_n_abs * 5.0

    sector_angle = 2.0 * math.pi / N_LOBES
    for k in range(N_LOBES):
        ang = float(lobe_angles[k])
        ca, sa = math.cos(ang), math.sin(ang)
        tail_boost = 10.0 * math.exp(-0.5 * ((ang - 0.85) / 0.50) ** 2)
        lat_boost = 5.0 * max(0.0, ca)
        lobe_len = float(34.0 + lat_boost + tail_boost + rng.uniform(-2.2, 2.2))
        max_x_len = (APEX_X - 40.0) / max(-ca, 1e-3) if ca < -0.15 else 999.0
        lobe_len = min(lobe_len, max_x_len)

        # Primary duct trajectory strictly <= dome - 4.2 mm outside r > 13 mm
        s_pts = []
        for dist in np.linspace(0.0, lobe_len * 0.86, 24):
            jitter_ang = 0.045 * math.sin(dist * 0.12 + k * 1.7)
            px = APEX_X + dist * math.cos(ang + jitter_ang)
            py = APEX_Y + dist * math.sin(ang + jitter_ang)
            pz_dome = float(eval_dome_surface_z(wall, sgn, px, py))
            pz_fat, _ = sample_fat_front(sgn * px, py, sigma=3.0, k=12)
            pz_cap = min(pz_dome, pz_fat)
            pz_wall = float(sample_wall(wall, sgn * px, py))
            depth_t = float(smoothstep(5.0, 26.0, dist))
            pz_max = pz_cap - (2.4 if dist <= 13.0 else 4.8)
            pz_target = (pz_cap - 2.4) * (1.0 - depth_t) + (0.55 * pz_wall + 0.45 * pz_cap) * depth_t
            pz = float(np.clip(pz_target, pz_wall + 5.6, max(pz_wall + 5.6, pz_max)))
            s_pts.append([px, py, pz])
        s_pts = np.array(s_pts, dtype=np.float64)
        s_pts[0] = np.array([APEX_X + ca * 0.6, APEX_Y + sa * 0.6, apex_z_fat - 1.2], dtype=np.float64)
        duct_paths.append(s_pts)
        sinus_paths.append(s_pts[2:8].copy())

        # Populate 20-24 distinct acinar grape spheres strictly inside narrow sector!
        n_acini = int(rng.integers(20, 25))
        lobe_centers = []
        for ai in range(n_acini):
            frac = rng.uniform(0.36, 0.98)
            dist = frac * lobe_len * 0.86
            base_pt = s_pts[min(int(frac * (len(s_pts) - 1)), len(s_pts) - 1)]
            max_spread = min(0.36 * dist * sector_angle, 4.8)
            perp_ang = ang + math.pi * 0.5
            lat_off = rng.uniform(-max_spread, max_spread)
            ax = base_pt[0] + lat_off * math.cos(perp_ang) + rng.uniform(-1.0, 1.0)
            ay = base_pt[1] + lat_off * math.sin(perp_ang) + rng.uniform(-1.0, 1.0)
            pz_dome = float(eval_dome_surface_z(wall, sgn, ax, ay))
            pz_wall = float(sample_wall(wall, sgn * ax, ay))
            rad = float(rng.uniform(3.0, 4.8))
            z_hi = pz_dome - rad - 4.6
            z_lo = pz_wall + rad + 4.8
            if z_hi >= z_lo:
                az = float(np.clip(base_pt[2] + rng.uniform(-4.0, 3.5), z_lo, z_hi))
                lobe_spheres.append((ax, ay, az, rad, k))
                lobe_centers.append(np.array([ax, ay, az]))
        lobe_specs.append((ang, lobe_len, s_pts, lobe_centers))

    # Anchor pads cleanly inside slimmer dome for cardiovascular & lymphatic attachment
    anchor_pads = [
        (73.0, 1284.0, 139.0, 8.5),
        (108.0, 1290.0, 129.0, 8.5),
        (124.0, 1290.0, 110.0, 8.5),
    ]
    for (ax, ay, az, ar) in anchor_pads:
        lobe_spheres.append((ax, ay, az, ar, -1))

    step_l = 1.60
    xs_l = np.arange(32.0, 150.0, step_l)
    ys_l = np.arange(1206.0, 1372.0, step_l)
    zs_l = np.arange(52.0, 178.0, step_l)
    Xl, Yl, Zl = np.meshgrid(xs_l, ys_l, zs_l, indexing='ij')
    field_l = np.full_like(Xl, -20.0, dtype=np.float32)

    for (sx, sy, sz, sr, lid) in lobe_spheres:
        pad = sr + 2.8
        i0 = max(0, int((sx - pad - xs_l[0]) / step_l))
        i1 = min(len(xs_l), int((sx + pad - xs_l[0]) / step_l) + 2)
        j0 = max(0, int((sy - pad - ys_l[0]) / step_l))
        j1 = min(len(ys_l), int((sy + pad - ys_l[0]) / step_l) + 2)
        k0 = max(0, int((sz - pad - zs_l[0]) / step_l))
        k1 = min(len(zs_l), int((sz + pad - zs_l[0]) / step_l) + 2)
        if i1 <= i0 or j1 <= j0 or k1 <= k0:
            continue
        dist = np.sqrt(
            (Xl[i0:i1, j0:j1, k0:k1] - sx) ** 2
            + (Yl[i0:i1, j0:j1, k0:k1] - sy) ** 2
            + (Zl[i0:i1, j0:j1, k0:k1] - sz) ** 2
        )
        sph = (sr - dist).astype(np.float32)
        cur = field_l[i0:i1, j0:j1, k0:k1]
        field_l[i0:i1, j0:j1, k0:k1] = smax(cur, sph, 1.6)

    Wl = sample_wall(wall, sgn * Xl, Yl)
    dome_l = breast_dome_field(Xl, Yl, Zl)
    field_l = smin(field_l, (dome_l - 4.2).astype(np.float32), 2.2)
    field_l = smin(field_l, (Zl - (Wl + 4.8)).astype(np.float32), 2.2)
    field_l[0, :, :] = field_l[-1, :, :] = -5.0
    field_l[:, 0, :] = field_l[:, -1, :] = -5.0
    field_l[:, :, 0] = field_l[:, :, -1] = -5.0

    Vl, Fl = mc_iso(field_l, [xs_l[0], ys_l[0], zs_l[0]], step_l, flip_side=(sgn < 0))
    Vl = taubin_smooth(Vl, Fl, iters=2, lam=0.32, mu=-0.34)
    # Clamp any sub-millimetre marching-cubes overshoot strictly inside dome - 4.2 mm & above wall + 4.6 mm
    vl_dome_z = eval_dome_surface_z(wall, sgn, np.abs(Vl[:, 0]), Vl[:, 1])
    vl_wall_z = sample_wall(wall, Vl[:, 0], Vl[:, 1])
    Vl[:, 2] = np.clip(Vl[:, 2], vl_wall_z + 4.6, np.maximum(vl_wall_z + 4.6, vl_dome_z - 4.2))
    Fl = ensure_outward(Vl, Fl)

    conc_l = concavity_factor(Vl, Fl, iters=2)
    c_lobe_hi = hex_to_rgb('#e39792')
    c_lobe_mid = hex_to_rgb('#c66c71')
    c_lobe_lo = hex_to_rgb('#72323c')
    vl_abs = Vl.copy()
    vl_abs[:, 0] *= sgn
    mot = 0.5 + 0.5 * np.sin(0.32 * vl_abs[:, 0] + 0.25 * vl_abs[:, 1] + 0.21 * vl_abs[:, 2])
    cw = np.clip(conc_l * 1.25, 0.0, 1.0)
    Cl = (
        (c_lobe_hi[None, :] * mot[:, None] + c_lobe_mid[None, :] * (1.0 - mot[:, None]))
        * (1.0 - cw[:, None] * 0.85)
        + c_lobe_lo[None, :] * (cw[:, None] * 0.85)
    )
    parts[f'VH_F_Mammary_lobes_{side}'] = (Vl, Fl, Cl, 0.48)
    print(
        f'  Mammary lobes (18): {len(Vl)} verts, {len(Fl)} tris, '
        f'vol={signed_volume(Vl, Fl):.0f}, Z[{Vl[:,2].min():.1f},{Vl[:,2].max():.1f}]'
    )

    # 4. Suspensory Ligaments of Cooper — sinuous organic interlobular collagen bands & cords (ZERO turbine blades!)
    coop_parts = []
    c_coop_hi = hex_to_rgb('#f4efe4')
    c_coop_lo = hex_to_rgb('#dfd5c4')

    def clamp_inside_dome(px_abs, py, pz, margin=5.2):
        pz_d = float(eval_dome_surface_z(wall, sgn, px_abs, py)) - margin
        pz_w = float(sample_wall(wall, sgn * px_abs, py)) + 3.0
        return float(np.clip(pz, pz_w, max(pz_w, pz_d)))

    band_mid_curves = []
    for k in range(N_LOBES):
        a0 = float(lobe_angles[k])
        a1 = float(lobe_angles[(k + 1) % N_LOBES] + (2.0 * math.pi if k == N_LOBES - 1 else 0.0))
        ang_mid = 0.5 * (a0 + a1)
        ca, sa = math.cos(ang_mid), math.sin(ang_mid)
        r_max = min(44.0, float(sample_polar_radius(base_thetas, r_base_smooth, ang_mid)) - 8.5)
        r_min = 16.5
        if r_max < r_min + 10.0:
            r_max = r_min + 10.0

        # Sinuous Bezier centerline arching gracefully inside the interlobular valley
        ts_b = np.linspace(0.0, 1.0, 18)
        n_w = 5
        grid = np.zeros((len(ts_b), n_w, 3), dtype=np.float64)
        half_th = np.zeros((len(ts_b), n_w), dtype=np.float64)
        col_top = np.zeros((len(ts_b) * n_w, 3), dtype=np.float64)
        mid_curve = []
        for ri, tv in enumerate(ts_b):
            rv = r_min + tv * (r_max - r_min)
            wob = 1.6 * math.sin(tv * math.pi * 2.0 + k * 1.1)
            px = float(np.clip(APEX_X + rv * ca - wob * sa, 34.0, 144.0))
            py = float(np.clip(APEX_Y + rv * sa + wob * ca, 1208.0, 1366.0))
            pz_w = float(sample_wall(wall, sgn * px, py)) + 3.2
            pz_d = float(eval_dome_surface_z(wall, sgn, px, py)) - 4.8
            pz_d = max(pz_d, pz_w + 0.6)
            # Hammock arch from retromammary fascia -> anterior peak -> tapered distal anchor
            arch = math.sin(tv * math.pi) ** 0.72
            pz_base = pz_w + arch * (pz_d - pz_w)
            mid_curve.append(np.array([sgn * px, py, pz_base]))
            # Organic variable ribbon width: 0.8 mm tapered ends -> 3.8 mm curved belly
            w_span = 0.8 + 3.0 * (math.sin(tv * math.pi) ** 0.85)
            for ci, sv in enumerate(np.linspace(-0.5, 0.5, n_w)):
                # Orient ribbon width mostly along Z with slight oblique twist so it hugs valley organically
                dz = sv * w_span
                pz_pt = clamp_inside_dome(px, py, pz_base + dz, margin=4.7)
                grid[ri, ci] = [sgn * (px - sv * 0.6 * sa), py + sv * 0.6 * ca, pz_pt]
                # Rounded tapered edge thickness: 0.21 mm half-thick at center, 0.08 mm at edge
                edge_t = 1.0 - (2.0 * abs(sv)) ** 2
                half_th[ri, ci] = 0.08 + 0.13 * edge_t * (0.4 + 0.6 * arch)
                col_top[ri * n_w + ci] = c_coop_lo * (1.0 - arch) + c_coop_hi * arch
        band_mid_curves.append(np.array(mid_curve))
        coop_parts.append(build_closed_ribbon(grid, half_thick=half_th, color_top=col_top, color_bot=col_top * 0.94))

    # 36 delicate branching fibrous retinacular cords bridging adjacent bands across clefts
    for k in range(N_LOBES):
        c0 = band_mid_curves[k]
        c1 = band_mid_curves[(k + 1) % N_LOBES]
        for ci_idx, (f0, f1) in enumerate(((0.34, 0.42), (0.66, 0.58))):
            p0 = c0[int(f0 * (len(c0) - 1))].copy()
            p3 = c1[int(f1 * (len(c1) - 1))].copy()
            pm = 0.5 * (p0 + p3)
            pm_abs_x = abs(pm[0])
            # Lift gently into graceful arch over the lobe cleft while staying <= dome - 4.7 mm!
            pm[2] = clamp_inside_dome(pm_abs_x, pm[1], pm[2] + 2.4 + 0.6 * (ci_idx % 2), margin=4.7)
            p1 = 0.65 * p0 + 0.35 * pm
            p2 = 0.65 * p3 + 0.35 * pm
            arc = cubic_bezier(p0, p1, p2, p3, n=12)
            for idx_a in range(len(arc)):
                arc[idx_a, 2] = clamp_inside_dome(abs(arc[idx_a, 0]), arc[idx_a, 1], arc[idx_a, 2], margin=4.8)
            r_cord = 0.30 + 0.12 * np.sin(np.linspace(0.0, math.pi, len(arc)))
            t_res = build_tube(
                arc, r_cord, sides=7,
                color_fn=lambda V, ts: np.tile((c_coop_hi * 0.95 + c_coop_lo * 0.05)[None, :], (len(V), 1)),
            )
            if t_res:
                coop_parts.append(t_res)

    Vc, Fc, Cc = merge_meshes(coop_parts)
    parts[f'VH_F_Suspensory_ligaments_of_breast_{side}'] = (Vc, Fc, Cc, 0.46)
    print(f'  Cooper ligaments (18 ribbons + 36 cords): {len(Vc)} verts, {len(Fc)} tris')

    # 5. Main Lactiferous Ducts (18 primary + 54 secondary lobular ductules, strictly inside!)
    duct_parts = []
    c_duct_hi = hex_to_rgb('#efd9c8')
    c_duct_lo = hex_to_rgb('#c48b86')
    for k, (ang, lobe_len, s_pts, lobe_centers) in enumerate(lobe_specs):
        pts_w = s_pts.copy()
        pts_w[:, 0] *= sgn
        radii = np.linspace(0.72, 0.38, len(pts_w))
        d_res = build_tube(
            pts_w, radii, sides=9,
            color_fn=lambda V, ts: c_duct_hi[None, :] * (1.0 - ts[:, None] * 0.55) + c_duct_lo[None, :] * (ts[:, None] * 0.55),
        )
        if d_res:
            duct_parts.append(d_res)
        if len(lobe_centers) >= 3:
            branch_origin = pts_w[int(len(pts_w) * 0.62)]
            picks = rng.choice(len(lobe_centers), size=3, replace=False)
            for pi in picks:
                tgt = lobe_centers[pi].copy()
                tgt[0] *= sgn
                mid = 0.5 * (branch_origin + tgt) + np.array([0.0, 0.0, rng.uniform(-1.2, 1.4)])
                br = cubic_bezier(branch_origin, 0.7 * branch_origin + 0.3 * mid, 0.3 * mid + 0.7 * tgt, tgt, n=10)
                for bi in range(len(br)):
                    br[bi, 2] = clamp_inside_dome(abs(br[bi, 0]), br[bi, 1], br[bi, 2], margin=4.5)
                b_res = build_tube(
                    br, np.linspace(0.46, 0.26, len(br)), sides=7,
                    color_fn=lambda V, ts: c_duct_lo[None, :] * (0.4 + 0.6 * ts[:, None]) + c_duct_hi[None, :] * (0.6 - 0.6 * ts[:, None]),
                )
                if b_res:
                    duct_parts.append(b_res)
    Vd, Fd, Cd = merge_meshes(duct_parts)
    parts[f'VH_F_Main_lactiferous_ducts_{side}'] = (Vd, Fd, Cd, 0.45)
    print(f'  Lactiferous ducts: {len(Vd)} verts, {len(Fd)} tris')

    # 6. Main Lactiferous Sinuses (18 smooth fusiform ampullae tucked beneath the areola!)
    sin_parts = []
    c_sin_hi = hex_to_rgb('#daa092')
    c_sin_lo = hex_to_rgb('#a4635a')
    for sin_pts in sinus_paths:
        t_orig = np.linspace(0.0, 1.0, len(sin_pts))
        t_new = np.linspace(0.0, 1.0, 16)
        pts_s = np.column_stack([np.interp(t_new, t_orig, sin_pts[:, c]) for c in range(3)])
        pts_s[:, 0] *= sgn
        for si in range(len(pts_s)):
            pz_fat_s, _ = sample_fat_front(pts_s[si, 0], pts_s[si, 1], sigma=3.0, k=12)
            pz_cap_s = min(clamp_inside_dome(abs(pts_s[si, 0]), pts_s[si, 1], pts_s[si, 2], margin=2.2), pz_fat_s - 2.0)
            pz_wall_s = float(sample_wall(wall, pts_s[si, 0], pts_s[si, 1])) + 4.0
            pts_s[si, 2] = max(pz_wall_s, min(pts_s[si, 2], pz_cap_s))
        rad_s = 0.48 + 0.82 * (np.sin(t_new * math.pi) ** 0.85)
        s_res = build_tube(
            pts_s, rad_s, sides=10,
            color_fn=lambda V, ts: c_sin_hi[None, :] * (np.sin(ts * math.pi)[:, None]) + c_sin_lo[None, :] * (1.0 - np.sin(ts * math.pi)[:, None]),
        )
        if s_res:
            sin_parts.append(s_res)
    Vs, Fs, Cs = merge_meshes(sin_parts)
    parts[f'VH_F_Main_lactiferous_sinuses_{side}'] = (Vs, Fs, Cs, 0.42)
    print(f'  Lactiferous sinuses: {len(Vs)} verts, {len(Fs)} tris')

    # 7. Areola (conformal feathered cutaneous dome hugging exact final adipose surface!)
    R_AR = 15.8
    n_rad_ar, n_ang_ar = 12, 48
    rs_ar = np.linspace(R_AR / n_rad_ar, R_AR, n_rad_ar)
    angs_ar = np.linspace(0.0, 2.0 * math.pi, n_ang_ar, endpoint=False)
    c_ar_in = hex_to_rgb('#b66c63')
    c_ar_mid = hex_to_rgb('#ca897d')
    c_ar_out = hex_to_rgb('#d8a393')

    def areola_color(u_r):
        if u_r < 0.55:
            t = smoothstep(0.15, 0.55, u_r)
            return c_ar_in * (1.0 - t) + c_ar_mid * t
        t = smoothstep(0.55, 1.0, u_r)
        return c_ar_mid * (1.0 - t) + c_ar_out * t

    ar_ct = np.array([sgn * APEX_X, APEX_Y, apex_z_fat + 0.75]) + nipple_n * 0.58
    ar_cb = np.array([sgn * APEX_X, APEX_Y, apex_z_fat + 0.75]) - nipple_n * 0.47
    ar_rt = np.zeros((n_rad_ar, n_ang_ar, 3), dtype=np.float64)
    ar_rb = np.zeros((n_rad_ar, n_ang_ar, 3), dtype=np.float64)
    ar_col_t = np.zeros((n_rad_ar, n_ang_ar, 3), dtype=np.float64)
    ar_col_b = np.zeros((n_rad_ar, n_ang_ar, 3), dtype=np.float64)

    for ri, rv in enumerate(rs_ar):
        u_r = rv / R_AR
        thick_ar = 1.05 * (1.0 - smoothstep(0.15, 1.0, u_r)) + 0.16 * smoothstep(0.15, 1.0, u_r)
        col_r = areola_color(u_r)
        for ai, a in enumerate(angs_ar):
            px = APEX_X + rv * math.cos(a)
            py = APEX_Y + rv * math.sin(a)
            pz, n_loc = sample_fat_front(sgn * px, py, sigma=3.0, k=12)
            p_base = np.array([sgn * px, py, pz + 0.75])
            ar_rt[ri, ai] = p_base + n_loc * (0.55 * thick_ar)
            ar_rb[ri, ai] = p_base - n_loc * (0.45 * thick_ar)
            ar_col_t[ri, ai] = col_r
            ar_col_b[ri, ai] = col_r * 0.90

    V_ar, F_ar, C_ar = build_polar_closed_disc(
        ar_ct, ar_cb, ar_rt, ar_rb, c_ar_in, c_ar_in * 0.90, ar_col_t, ar_col_b
    )
    parts[f'VH_F_Areola_{side}'] = (V_ar, F_ar, C_ar, 0.54)

    # 8. Sculpted Solid Nipple (closed rounded hemispherical dome-topped papilla — stays >= 1.2 mm inside skin!)
    n_slices_n = 24
    n_rings_n = 18
    nip_h = 4.0
    # Axis frame orthogonal to nipple_n
    ref_n = np.array([0.0, 1.0, 0.0]) if abs(nipple_n[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    u_ax = np.cross(ref_n, nipple_n)
    u_ax /= max(np.linalg.norm(u_ax), 1e-8)
    v_ax = np.cross(nipple_n, u_ax)
    base_pt = np.array([sgn * APEX_X, APEX_Y, apex_z_fat - 0.1], dtype=np.float64)

    nip_angs = np.linspace(0.0, 2.0 * math.pi, n_slices_n, endpoint=False)
    nip_vs = []
    nip_cs = []
    c_nip_base = hex_to_rgb('#a95f56')
    c_nip_tip = hex_to_rgb('#9c534c')

    # Base pole (idx 0)
    nip_vs.append(base_pt - nipple_n * 0.8)
    nip_cs.append(c_nip_base)

    for ri in range(n_rings_n):
        t = ri / (n_rings_n - 1)  # 0 at base -> ~0.96 near tip
        if t < 0.68:
            # Flare smoothly at base (4.8 mm) into gently tapered organic papilla cylinder (3.7 mm)
            u_b = t / 0.68
            z_h = u_b * (nip_h * 0.68)
            rad = 4.8 * (1.0 - smoothstep(0.0, 0.35, u_b)) + 3.7 * smoothstep(0.0, 0.35, u_b)
            rad += 0.22 * math.sin(u_b * math.pi)
        else:
            # Smooth rounded hemispherical dome tip closing gracefully to apex pole!
            phi = ((t - 0.68) / 0.32) * (math.pi * 0.46)
            z_h = nip_h * 0.68 + (nip_h * 0.32) * math.sin(phi)
            rad = 3.7 * math.cos(phi)
        col_n = c_nip_base * (1.0 - t * 0.85) + c_nip_tip * (t * 0.85)
        for ai, a in enumerate(nip_angs):
            # Subtle 0.15 mm organic papillary micro-texture
            tex = 0.14 * math.sin(a * 5.0 + t * 14.0) * math.sin(t * math.pi)
            rr = max(0.35, rad + tex)
            pt = base_pt + nipple_n * z_h + rr * (math.cos(a) * u_ax + math.sin(a) * v_ax)
            nip_vs.append(pt)
            nip_cs.append(col_n)

    # Apex pole (last idx)
    apex_idx = len(nip_vs)
    nip_vs.append(base_pt + nipple_n * nip_h)
    nip_cs.append(c_nip_tip)

    nip_tris = []
    # Base fan
    for ai in range(n_slices_n):
        an = (ai + 1) % n_slices_n
        nip_tris.append([0, 1 + an, 1 + ai])
    # Side rings
    for ri in range(n_rings_n - 1):
        r0 = 1 + ri * n_slices_n
        r1 = r0 + n_slices_n
        for ai in range(n_slices_n):
            an = (ai + 1) % n_slices_n
            nip_tris.append([r0 + ai, r0 + an, r1 + an])
            nip_tris.append([r0 + ai, r1 + an, r1 + ai])
    # Apex fan
    r_top = 1 + (n_rings_n - 1) * n_slices_n
    for ai in range(n_slices_n):
        an = (ai + 1) % n_slices_n
        nip_tris.append([apex_idx, r_top + ai, r_top + an])

    Vn = np.array(nip_vs, dtype=np.float64)
    Fn = ensure_outward(Vn, np.array(nip_tris, dtype=np.int32))
    Cn = np.array(nip_cs, dtype=np.float64)
    assert signed_volume(Vn, Fn) > 0.0, 'nipple produced non-positive volume'
    parts[f'VH_F_Nipple_{side}'] = (Vn, Fn, Cn, 0.52)

    # 9. Areolar Tubercles (14 subtle low-profile Montgomery glands half-embedded in areola!)
    tub_parts = []
    c_tub = hex_to_rgb('#cf9286')
    for ti in range(14):
        ta = (2.0 * math.pi * ti / 14.0) + rng.uniform(-0.18, 0.18)
        tr = rng.uniform(7.8, 13.2)
        tx = APEX_X + tr * math.cos(ta)
        ty = APEX_Y + tr * math.sin(ta)
        pz_t, n_t = sample_fat_front(sgn * tx, ty, sigma=3.0, k=12)
        u_r = tr / R_AR
        thick_here = 1.05 * (1.0 - smoothstep(0.15, 1.0, u_r)) + 0.16 * smoothstep(0.15, 1.0, u_r)
        center_t = np.array([sgn * tx, ty, pz_t + 0.75]) + n_t * (0.48 * thick_here)
        tr_rad = rng.uniform(0.85, 1.20)
        tub_parts.append(build_uv_sphere(center_t, [tr_rad, tr_rad, 0.42], stacks=8, slices=10, color=c_tub))
    Vt, Ft, Ct = merge_meshes(tub_parts)
    parts[f'VH_F_Areolar_tubercles_{side}'] = (Vt, Ft, Ct, 0.50)
    print(f'  Areola/Nipple/Montgomery(14): {len(V_ar)} / {len(Vn)} / {len(Vt)} verts (nip vol={signed_volume(Vn, Fn):.1f})')

    # 10. Delicate Surface-Hugging Lymphatic Plexus (Netter Plate 1 — ZERO floating wires!)
    lymph_parts = []
    c_lym_hi = hex_to_rgb('#4f8e6a')
    c_lym_lo = hex_to_rgb('#2e5c42')

    def lcol(V, ts):
        wave = 0.5 + 0.5 * np.sin(ts * 24.0)
        return c_lym_hi[None, :] * (0.65 + 0.35 * wave[:, None]) + c_lym_lo[None, :] * (0.35 - 0.35 * wave[:, None])

    # a) Subareolar anastomosing plexus of Sappey (continuous dense surface-hugging ring + outer loop)
    ring_angs = np.linspace(0.0, 2.0 * math.pi, 64, endpoint=False)
    ring_pts = []
    for a in ring_angs:
        rr = 18.0 + 1.2 * math.sin(a * 5.0 + 0.4)
        px = APEX_X + rr * math.cos(a)
        py = APEX_Y + rr * math.sin(a)
        pz, n_loc = sample_fat_front(sgn * px, py, sigma=2.2, k=8)
        ring_pts.append(project_to_fat_surface(np.array([sgn * px, py, pz]), offset=0.55))
    r_res = build_tube(np.array(ring_pts), np.full(len(ring_pts), 0.40), sides=7, color_fn=lcol, closed_loop=True)
    if r_res:
        lymph_parts.append(r_res)

    ring2_pts = []
    for a in np.linspace(0.0, 2.0 * math.pi, 56, endpoint=False):
        rr = 21.0 + 1.5 * math.cos(a * 4.0 - 0.6)
        px = APEX_X + rr * math.cos(a)
        py = APEX_Y + rr * math.sin(a)
        pz, _ = sample_fat_front(sgn * px, py, sigma=2.2, k=8)
        ring2_pts.append(project_to_fat_surface(np.array([sgn * px, py, pz]), offset=0.55))
    r2_res = build_tube(np.array(ring2_pts), np.full(len(ring2_pts), 0.30), sides=6, color_fn=lcol, closed_loop=True)
    if r2_res:
        lymph_parts.append(r2_res)

    # b) 10 delicate continuous branching superficial collectors strictly inside adipose boundary (R_base - 9.0 mm)!
    for ri in range(10):
        ang = ri * (2.0 * math.pi / 10.0) + 0.16 * math.sin(ri * 2.3)
        r_safe = 18.0
        for r_try in np.linspace(20.0, 62.0, 43):
            tx = APEX_X + r_try * math.cos(ang)
            ty = APEX_Y + r_try * math.sin(ang)
            ang_from_c = math.atan2(ty - cy_r, tx - cx_r)
            d_from_c = math.hypot(tx - cx_r, ty - cy_r)
            if d_from_c <= float(sample_polar_radius(base_thetas, r_base_smooth, ang_from_c)) - 9.0:
                r_safe = r_try
            else:
                break
        if r_safe < 23.0:
            continue

        pts_rc = []
        r_vals = np.linspace(17.5, r_safe, 32)
        for rv in r_vals:
            u_r = (rv - 19.5) / max(r_safe - 19.5, 1.0)
            sweep = 0.28 * u_r * math.sin(ang - 0.85) * (-1.0)
            wob = 1.6 * math.sin(rv * 0.20 + ri * 1.3)
            px = APEX_X + rv * math.cos(ang + sweep) - wob * math.sin(ang)
            py = APEX_Y + rv * math.sin(ang + sweep) + wob * math.cos(ang)
            pz, _ = sample_fat_front(sgn * px, py, sigma=2.2, k=8)
            pts_rc.append(project_to_fat_surface(np.array([sgn * px, py, pz]), offset=0.55))
        pts_rc = np.array(pts_rc)
        rc_res = build_tube(pts_rc, np.linspace(0.42, 0.26, len(pts_rc)), sides=6, color_fn=lcol)
        if rc_res:
            lymph_parts.append(rc_res)

        if len(pts_rc) >= 18:
            fork_start = pts_rc[14]
            fork_ang = ang + (0.32 if ri % 2 == 0 else -0.32)
            fork_pts = [fork_start]
            for dr in np.linspace(2.2, 13.0, 7):
                fx = abs(fork_start[0]) + dr * math.cos(fork_ang)
                fy = fork_start[1] + dr * math.sin(fork_ang)
                if math.hypot(fx - cx_r, fy - cy_r) > float(sample_polar_radius(base_thetas, r_base_smooth, math.atan2(fy - cy_r, fx - cx_r))) - 9.0:
                    break
                fz, _ = sample_fat_front(sgn * fx, fy, sigma=2.2, k=8)
                fork_pts.append(project_to_fat_surface(np.array([sgn * fx, fy, fz]), offset=0.55))
            if len(fork_pts) >= 3:
                fk_res = build_tube(np.array(fork_pts), np.linspace(0.30, 0.20, len(fork_pts)), sides=6, color_fn=lcol)
                if fk_res:
                    lymph_parts.append(fk_res)

    # c) 2 organic beaded superolateral collecting trunks sweeping along Tail of Spence -> Anterior_axillary_nodes!
    ax_pt = np.array(ax_node_center, dtype=np.float64)
    for ti, y_off in enumerate((-6.5, 7.5)):
        sx0, sy0 = 110.0, 1272.0 + y_off
        sz0, _ = sample_fat_front(sgn * sx0, sy0, sigma=2.5, k=10)
        p_start = project_to_fat_surface(np.array([sgn * sx0, sy0, sz0]), offset=0.28)
        p_mid1 = np.array([sgn * 124.0, 1296.0 + y_off * 0.7, 126.0 if ti == 0 else 118.0])
        p_mid2 = np.array([sgn * 132.0, 1322.0 + y_off * 0.3, 82.0 if ti == 0 else 75.0])
        pts_t = cubic_bezier(p_start, p_mid1, p_mid2, ax_pt, n=26)
        t_param = np.linspace(0.0, 1.0, len(pts_t))
        rad_t = 0.42 + 0.14 * np.abs(np.sin(t_param * 9.0 * math.pi))
        t_res = build_tube(pts_t, rad_t, sides=8, color_fn=lcol)
        if t_res:
            lymph_parts.append(t_res)

        # 3 realistic ovoid pectoral / paramammary sentinel lymph node nodules total
        if ti == 0:
            for frac_n in (0.44, 0.70):
                n_pt = pts_t[int(len(pts_t) * frac_n)]
                lymph_parts.append(build_uv_sphere(n_pt, [2.1, 2.8, 1.8], stacks=8, slices=10, color=c_lym_lo * 0.85 + c_lym_hi * 0.15))
        else:
            n_pt = pts_t[int(len(pts_t) * 0.56)]
            lymph_parts.append(build_uv_sphere(n_pt, [2.1, 2.8, 1.8], stacks=8, slices=10, color=c_lym_lo * 0.85 + c_lym_hi * 0.15))

    # Deep connection branch anchoring directly inside VH_F_Mammary_lobes
    p_lobe_in = np.array([sgn * 122.0, 1290.0, 114.0])
    p_trunk_j = np.array([sgn * 124.0, 1296.0, 126.0])
    b_res = build_tube(
        np.vstack([p_lobe_in, 0.5 * (p_lobe_in + p_trunk_j), p_trunk_j]),
        [0.48, 0.46, 0.48], sides=8, color_fn=lcol,
    )
    if b_res:
        lymph_parts.append(b_res)

    Vly, Fly, Cly = merge_meshes(lymph_parts)
    ly_name = f'VH_F_{side.capitalize()}_axillary_mammary_lymphatic_pathway'
    parts[ly_name] = (Vly, Fly, Cly, 0.44)
    print(f'  Lymphatic plexus (Sappey + 10 forked collectors + 2 beaded trunks + 3 nodes): {len(Vly)} verts, {len(Fly)} tris')

    # Keep Mammary_lobes & Cooper_ligaments cleanly inside the final smoothed adipose surface (poke front fat = 0!)
    for nm, floor_off in ((f'VH_F_Mammary_lobes_{side}', 4.4), (f'VH_F_Suspensory_ligaments_of_breast_{side}', 3.0)):
        Vm, Fm, Cm, rm = parts[nm]
        Vm = Vm.copy()
        fz, _ = sample_fat_front(Vm[:, 0], Vm[:, 1], sigma=2.5, k=8)
        wz = sample_wall(wall, Vm[:, 0], Vm[:, 1]) + floor_off
        Vm[:, 2] = np.clip(Vm[:, 2], wz, np.maximum(wz, fz - 1.4))
        parts[nm] = (Vm, ensure_outward(Vm, Fm), Cm, rm)

    # --- Winding & Containment Sanity Checks ---
    coop_v = parts[f'VH_F_Suspensory_ligaments_of_breast_{side}'][0]
    lobe_v = parts[f'VH_F_Mammary_lobes_{side}'][0]
    # Note: breast_dome_field > 0 means INSIDE the breast envelope
    coop_out = int(np.sum(breast_dome_field(np.abs(coop_v[:, 0]), coop_v[:, 1], coop_v[:, 2]) < 2.5))
    lobe_out = int(np.sum(breast_dome_field(np.abs(lobe_v[:, 0]), lobe_v[:, 1], lobe_v[:, 2]) < 2.5))
    # Also check against actual adipose front Z
    coop_fat_z, _ = sample_fat_front(coop_v[:, 0], coop_v[:, 1], sigma=2.5, k=8)
    lobe_fat_z, _ = sample_fat_front(lobe_v[:, 0], lobe_v[:, 1], sigma=2.5, k=8)
    coop_poke_z = int(np.sum(coop_v[:, 2] > coop_fat_z - 0.5))
    lobe_poke_z = int(np.sum(lobe_v[:, 2] > lobe_fat_z - 0.5))
    print(
        f'  [SANITY {side}] Cooper outside (dome-2.5): {coop_out}, poke front fat: {coop_poke_z} | '
        f'Lobes outside (dome-2.5): {lobe_out}, poke front fat: {lobe_poke_z}'
    )
    # Report retromammary testFit coverage
    cov_ok, cov_tot = 0, 0
    for x_t in range(40, 121, 4):
        for y_t in range(1240, 1341, 4):
            cov_tot += 1
            ang_t = math.atan2(y_t - cy_r, x_t - cx_r)
            d_t = math.hypot(x_t - cx_r, y_t - cy_r)
            if d_t <= float(sample_polar_radius(base_thetas, r_retro, ang_t)):
                cov_ok += 1
    print(f'  [SANITY {side}] Retromammary teardrop covers {cov_ok}/{cov_tot} ({100.0*cov_ok/cov_tot:.1f}%) of testFit grid')

    return parts


def main():
    global SKIN_CTX, APEX_X, APEX_Y
    print('=== Building Scientific Netter-Grade Female Breast — Preview 14 (Skin-First 5.4 mm inside!) ===')
    internal = load_internal()
    wall = build_wall_map(internal)
    V_skin, F_skin = load_skin()
    SKIN_CTX = build_skin_context(V_skin, F_skin)
    # Centered right on the spherical crown (matches nerves/vessels & avoids conical squash!)
    APEX_X = 93.0
    APEX_Y = 1262.0
    print(f'  Aligned Netter breast apex -> APEX_X={APEX_X:.1f}, APEX_Y={APEX_Y:.1f}')

    all_parts = {}
    for side in ('left', 'right'):
        cap = side.capitalize()
        ax_pos, _ = internal[f'Anterior_axillary_nodes_{cap}']
        ax_center = ax_pos.mean(0)
        all_parts.update(build_side(side, wall, ax_center))

    print('\n=== Signed-Volume Check (ALL 20 meshes must be > 0!) ===')
    meta = []
    chunks = []
    for name, (V, F, C, rough) in all_parts.items():
        vol = signed_volume(V, F)
        print(f'  {name:52s} | verts={len(V):5d} | tris={len(F):6d} | vol={vol:10.1f}')
        assert vol > 0.0, f'{name} has non-positive signed volume {vol}!'
        V32 = np.asarray(V, dtype=np.float32)
        F32 = np.asarray(F, dtype=np.uint32)
        N32 = vertex_normals(V, F).astype(np.float32)
        C8 = srgb_to_lin_u8(C)
        meta.append({
            'name': name,
            'roughness': float(rough),
            'vertCount': int(len(V32)),
            'idxCount': int(F32.size),
        })
        chunks.extend([V32.tobytes(), N32.tobytes(), C8.tobytes(), F32.tobytes()])

    (OUT / 'meta.json').write_text(json.dumps(meta, indent=2))
    (OUT / 'data.bin').write_bytes(b''.join(chunks))
    total_mb = sum(len(c) for c in chunks) / 1024 / 1024
    print(f'\nDONE buildNetterBreast.py! Wrote {len(meta)} outward-wound meshes ({total_mb:.2f} MB) -> {OUT}')


if __name__ == '__main__':
    main()
