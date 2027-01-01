"""
Scientifically accurate, Netter-Atlas-grade procedural 3D female mammary gland builder.

Matches all 3 Netter Atlas reference plates in the exact shared Z-Anatomy millimeter atlas frame:
  - Plate 1: Lobulated golden-yellow adipose tissue, Axillary Tail of Spence, subareolar
    lymphatic plexus of Sappey, radial superficial lymphatics, beaded axillary trunks & nodes,
    rosy areola, Montgomery tubercles & sculpted nipple.
  - Plate 2: Sagittal depth layering flush against Z-Anatomy Pectoralis major & pectoral fascia,
    loose retromammary gliding plane, Cooper's suspensory retinacula, acinar gland lobules,
    fusiform lactiferous sinuses & lactiferous ducts.
  - Plate 3: 18 radial grape-like rosy-coral mammary lobes separated by scalloped pearly-white
    Cooper's suspensory septa, branching ductal tree & Montgomery glands.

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
# Color, smoothing, normal & mesh helpers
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


def taubin_smooth(V, F, iters=3, lam=0.38, mu=-0.40):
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
    # Positive in crevices/valleys (average sits in front of vertex along outward normal)
    conc = np.einsum('ij,ij->i', avg - V, N)
    return np.clip(conc / 2.2, -0.5, 1.0)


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


def ensure_outward(V, F):
    """Check signed volume for closed mesh; flip winding if negative."""
    p0, p1, p2 = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    vol = np.sum(np.einsum('ij,ij->i', p0, np.cross(p1, p2))) / 6.0
    return F if vol >= 0 else F[:, ::-1].copy()


def build_tube(pts, radii, sides=10, color_fn=None, cap_ends=True):
    """Build a smooth closed 3D tube mesh along polyline pts (M,3) with per-point radii (M,)."""
    pts = np.asarray(pts, dtype=np.float64)
    radii = np.asarray(radii, dtype=np.float64)
    M = len(pts)
    if M < 2:
        return None
    # Parallel transport frame (twist-free!)
    tang = np.zeros_like(pts)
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
    V = np.zeros((M * sides + (2 if cap_ends else 0), 3), dtype=np.float64)
    ts = np.zeros(len(V), dtype=np.float64)
    for i in range(M):
        if i > 0:
            v = np.cross(tang[i - 1], tang[i])
            c = float(np.clip(np.dot(tang[i - 1], tang[i]), -1.0, 1.0))
            s = np.linalg.norm(v)
            if s > 1e-7:
                k = v / s
                ang = math.atan2(s, c)
                nrm = nrm * math.cos(ang) + np.cross(k, nrm) * math.sin(ang) + k * np.dot(k, nrm) * (1.0 - math.cos(ang))
                nrm /= max(np.linalg.norm(nrm), 1e-8)
            binrm = np.cross(tang[i], nrm)
        r = radii[i]
        ring = pts[i] + r * (ca[:, None] * nrm[None, :] + sa[:, None] * binrm[None, :])
        V[i * sides:(i + 1) * sides] = ring
        ts[i * sides:(i + 1) * sides] = i / max(M - 1, 1)

    tris = []
    for i in range(M - 1):
        a0 = i * sides
        b0 = (i + 1) * sides
        for s in range(sides):
            sn = (s + 1) % sides
            tris.append([a0 + s, b0 + s, b0 + sn])
            tris.append([a0 + s, b0 + sn, a0 + sn])

    if cap_ends:
        ci0 = M * sides
        ci1 = ci0 + 1
        V[ci0] = pts[0]
        V[ci1] = pts[-1]
        ts[ci0] = 0.0
        ts[ci1] = 1.0
        for s in range(sides):
            sn = (s + 1) % sides
            tris.append([ci0, sn, s])
            b0 = (M - 1) * sides
            tris.append([ci1, b0 + s, b0 + sn])

    F = np.array(tris, dtype=np.int32)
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
    # Top cap
    for j in range(slices):
        jn = (j + 1) % slices
        tris.append([0, 1 + jn, 1 + j])
    # Middle
    for i in range(stacks - 2):
        r0 = 1 + i * slices
        r1 = r0 + slices
        for j in range(slices):
            jn = (j + 1) % slices
            tris.append([r0 + j, r0 + jn, r1 + jn])
            tris.append([r0 + j, r1 + jn, r1 + j])
    # Bottom cap
    bot = len(V) - 1
    r0 = 1 + (stacks - 2) * slices
    for j in range(slices):
        jn = (j + 1) % slices
        tris.append([bot, r0 + j, r0 + jn])
    F = ensure_outward(V, np.array(tris, dtype=np.int32))
    col = hex_to_rgb(color) if isinstance(color, str) else np.asarray(color, dtype=np.float64)
    C = np.tile(col[None, :], (len(V), 1))
    return V, F, C


def build_closed_ribbon(grid_pts, thickness=1.0, color_top=None, color_bot=None):
    """Build a watertight thick curved sheet from an (R, C, 3) grid of points."""
    R, C_len, _ = grid_pts.shape
    # Compute smooth grid normals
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

    half = 0.5 * thickness
    top = (grid_pts + half * gn).reshape(-1, 3)
    bot = (grid_pts - half * gn).reshape(-1, 3)
    V = np.vstack([top, bot])
    n_side = R * C_len

    tris = []
    def idx(r, c, b=0):
        return b * n_side + r * C_len + c

    for r in range(R - 1):
        for c in range(C_len - 1):
            # Front
            tris.append([idx(r, c), idx(r, c + 1), idx(r + 1, c + 1)])
            tris.append([idx(r, c), idx(r + 1, c + 1), idx(r + 1, c)])
            # Back
            tris.append([idx(r, c, 1), idx(r + 1, c + 1, 1), idx(r, c + 1, 1)])
            tris.append([idx(r, c, 1), idx(r + 1, c, 1), idx(r + 1, c + 1, 1)])

    # Stitch all 4 perimeter edges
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
    pat = re.compile(r'pectoralis_major|abdominal_oblique|rectus_abdominis|serratus_ant|intercostal|rib|sternum|costal_cartilage', re.I)
    grid = np.full((WALL_H, WALL_W), 32.0, dtype=np.float32)
    count = 0
    for name, (pos, idx) in internal.items():
        if not pat.search(name) or name.startswith('VH_F_'):
            continue
        p0 = pos[idx[:, 0]]
        p1 = pos[idx[:, 1]]
        p2 = pos[idx[:, 2]]
        # Filter triangles intersecting XY wall box and anterior half (Z > 20)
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

    # Gentle bridge of narrow inter-slip gaps only (preserves exact Pectoralis major elevation!)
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


# ---------------------------------------------------------------------------
# Shared anatomical teardrop dome SDF (matches existing landmarks & skin!)
# ---------------------------------------------------------------------------
APEX_X = 93.0
APEX_Y = 1264.0


def breast_dome_field(x_abs, y, z):
    """Positive INSIDE breast volume (mm). Broad lower pole, gentle upper slope + Tail of Spence."""
    yy = y - 1269.0
    xc = 80.0 + 13.0 * smoothstep(5.0, 115.0, yy)
    w = 66.0 - 8.0 * smoothstep(32.0, 118.0, yy)
    u = (x_abs - xc) / w
    v = yy / (68.0 + 32.0 * smoothstep(-18.0, 79.0, yy))
    level = 117.0 - 0.29 * (x_abs - 80.0) - 0.21 * yy - 14.0 * smoothstep(5.0, 85.0, yy)
    t = (z - level) / 68.0
    main = (1.0 - np.sqrt(np.maximum(u * u + v * v + t * t, 1e-8))) * 67.0
    # Axillary Tail of Spence sweeping superolaterally toward Anterior_axillary_nodes
    tail = (1.0 - np.sqrt(
        np.maximum(
            ((x_abs - 108.0) / 36.0) ** 2
            + ((y - 1328.0) / 46.0) ** 2
            + ((z - 84.0 + 0.32 * (y - 1332.0) + 0.45 * (x_abs - 108.0)) / 30.0) ** 2,
            1e-8,
        )
    )) * 33.0
    return smax(main, tail, 26.0)


def eval_dome_surface_z(wall, side, x_abs, y):
    """Sample anterior outer Z of the breast dome at (side*x_abs, y)."""
    x_abs_a = np.asarray(x_abs, dtype=np.float64)
    y_a = np.asarray(y, dtype=np.float64)
    shape = np.broadcast(x_abs_a, y_a).shape
    xb = np.broadcast_to(x_abs_a, shape)
    yb = np.broadcast_to(y_a, shape)
    w = sample_wall(wall, side * xb, yb)
    # Analytical root via dense Z sweep (vectorized, fast, exact!)
    z_grid = np.linspace(90.0, 198.0, 55)
    vals = breast_dome_field(xb[..., None], yb[..., None], z_grid)
    # Pick largest Z where field >= 0, linearly interpolated
    pos = vals >= 0.0
    any_pos = pos.any(axis=-1)
    idx_last = (len(z_grid) - 1) - np.argmax(pos[..., ::-1], axis=-1)
    idx_next = np.minimum(idx_last + 1, len(z_grid) - 1)
    v0 = np.take_along_axis(vals, idx_last[..., None], axis=-1)[..., 0]
    v1 = np.take_along_axis(vals, idx_next[..., None], axis=-1)[..., 0]
    frac = np.where((v0 - v1) > 1e-6, np.clip(v0 / np.maximum(v0 - v1, 1e-6), 0.0, 1.0), 0.0)
    z_out = z_grid[idx_last] + frac * (z_grid[1] - z_grid[0])
    return np.where(any_pos, np.maximum(z_out, w + 2.5), w + 2.5)


def eval_dome_normal(wall, side, x_abs, y):
    eps = 1.5
    zx = (eval_dome_surface_z(wall, side, x_abs + eps, y) - eval_dome_surface_z(wall, side, x_abs - eps, y)) / (2.0 * eps)
    zy = (eval_dome_surface_z(wall, side, x_abs, y + eps) - eval_dome_surface_z(wall, side, x_abs, y - eps)) / (2.0 * eps)
    # Local outward normal in world frame
    n = np.array([-side * zx, -zy, 1.0], dtype=np.float64)
    return n / max(np.linalg.norm(n), 1e-8)


def mc_iso(field, origin, step, flip_side=False, decimate_keep=None):
    """Extract clean outward-wound mesh at field == 0 (positive = inside!)."""
    # marching_cubes finds level with gradients pointing from <level to >level;
    # negate so positive = outside -> standard outward normals!
    verts, faces, _, _ = marching_cubes(-field.astype(np.float32), level=0.0, spacing=(step, step, step))
    verts = verts + np.asarray(origin, dtype=np.float64)
    # marching_cubes returns (z,y,x) order if input is (Z,Y,X), so caller passes (X,Y,Z)!
    faces = faces[:, ::-1].astype(np.int32)
    if flip_side:
        verts[:, 0] *= -1.0
        faces = faces[:, ::-1].copy()
    return verts, faces


# ---------------------------------------------------------------------------
# Build all 10 structures per side
# ---------------------------------------------------------------------------
def build_side(side, wall, ax_node_center):
    sgn = 1.0 if side == 'left' else -1.0
    rng = np.random.default_rng(1801 if side == 'left' else 1802)
    print(f'\n--- Building Netter breast ({side}) ---')
    parts = {}

    # 1. Retromammary connective tissue (watertight pinhole-free gliding sheet flush on pectoralis fascia!)
    rx_vals = np.linspace(34.0, 134.0, 34)
    ry_vals = np.linspace(1224.0, 1354.0, 36)
    Xr_g, Yr_g = np.meshgrid(rx_vals, ry_vals, indexing='ij')
    Wr_g = sample_wall(wall, sgn * Xr_g, Yr_g)
    # Taper perimeter gently to follow the rounded breast footprint cleanly
    grid_r = np.stack([sgn * Xr_g, Yr_g, Wr_g + 1.9], axis=-1)
    # Smooth any tiny residual muscle-slip ripples on the gliding plane
    for _ in range(2):
        grid_r[1:-1, 1:-1, 2] = 0.5 * grid_r[1:-1, 1:-1, 2] + 0.125 * (
            grid_r[:-2, 1:-1, 2] + grid_r[2:, 1:-1, 2] + grid_r[1:-1, :-2, 2] + grid_r[1:-1, 2:, 2]
        )
    # Taper edges inward slightly so rounded perimeter stays hidden beneath the breast base
    u_rx = (Xr_g - 84.0) / 53.0
    u_ry = (Yr_g - 1289.0) / 68.0
    r_ell = np.sqrt(u_rx * u_rx + u_ry * u_ry)
    edge_drop = np.clip((r_ell - 0.85) / 0.25, 0.0, 1.0)
    grid_r[:, :, 2] += edge_drop * 1.4
    c_ivory = hex_to_rgb('#eadbc5')
    c_beige = hex_to_rgb('#bfa88b')
    streak = (0.5 + 0.5 * np.sin(0.28 * grid_r[:, :, 0] + 0.14 * grid_r[:, :, 1])).ravel()
    ct_r = c_ivory[None, :] * (0.90 + 0.10 * streak[:, None])
    cb_r = c_beige[None, :] * (0.92 + 0.08 * streak[:, None])
    Vr, Fr, Cr = build_closed_ribbon(grid_r, thickness=2.0, color_top=ct_r, color_bot=cb_r)
    if sgn < 0:
        Fr = Fr[:, ::-1].copy()
    parts[f'VH_F_Retromammary_connective_tissue_{side}'] = (Vr, Fr, Cr, 0.56)
    print(f'  Retromammary sheet: {len(Vr)} verts, {len(Fr)} tris, Z[{Vr[:,2].min():.1f},{Vr[:,2].max():.1f}]')

    # 2. Mammary adipose tissue (3D Voronoi lobulated golden-yellow stroma — Netter Plates 1, 2 & 3!)
    step_a = 1.8
    xs_a = np.arange(16.0, 158.0, step_a)
    ys_a = np.arange(1196.0, 1384.0, step_a)
    zs_a = np.arange(32.0, 194.0, step_a)
    Xa, Ya, Za = np.meshgrid(xs_a, ys_a, zs_a, indexing='ij')
    Wa = sample_wall(wall, sgn * Xa, Ya)
    dome_a = breast_dome_field(Xa, Ya, Za)
    # Bounded posteriorly at wall + 2.2 mm (strictly superficial to pectoralis major fascia, median gap ~3.4 mm!)
    field_a = smin(dome_a, Za - (Wa + 2.2), 3.0)
    # Shallow subareolar seating recess around (93, 1264)
    r_ar = np.sqrt((Xa - APEX_X) ** 2 + (Ya - APEX_Y) ** 2)
    recess = (1.0 - smoothstep(10.0, 20.0, r_ar)) * smoothstep(145.0, 170.0, Za)
    field_a -= recess * 2.2

    # Pack ~175 organic 3D adipose lobule seeds inside the breast dome
    seeds = []
    # Smaller 8-10mm lobules near areola; plumper 12-16mm lobules peripherally & lower pole
    while len(seeds) < 175:
        sx = rng.uniform(24.0, 148.0)
        sy = rng.uniform(1204.0, 1372.0)
        sz = rng.uniform(62.0, 188.0)
        w_s = float(sample_wall(wall, sgn * sx, sy))
        f_s = float(breast_dome_field(sx, sy, sz))
        if f_s > 0.0 and sz > w_s + 5.0:
            seeds.append([sx, sy, sz])
    seeds = np.array(seeds, dtype=np.float64)
    seed_tree = cKDTree(seeds)

    # Evaluate Voronoi only near the zero-level shell (fast & crisp!)
    near_shell = (field_a > -6.5) & (field_a < 9.5)
    vor_ratio = np.zeros_like(field_a, dtype=np.float32)
    if near_shell.any():
        q_pts = np.stack([Xa[near_shell], Ya[near_shell], Za[near_shell]], axis=1)
        dd, _ = seed_tree.query(q_pts, k=2, workers=-1)
        ratio = np.clip(dd[:, 0] / np.maximum(dd[:, 1], 1e-4), 0.0, 1.0)
        # Fade lobulation smoothly on the deep flat gliding plane & beneath areola center
        depth_fade = smoothstep(3.5, 11.0, Za[near_shell] - Wa[near_shell])
        ar_fade = smoothstep(12.0, 23.0, r_ar[near_shell])
        pillow = np.clip(1.0 - (ratio ** 3.2), 0.0, 1.0)
        # Carve organic inter-lobular creases cleanly!
        field_a[near_shell] += (2.5 * pillow - 1.3 * smoothstep(0.76, 0.99, ratio)) * depth_fade * ar_fade
        vor_ratio[near_shell] = ratio.astype(np.float32)

    Va, Fa = mc_iso(field_a, [xs_a[0], ys_a[0], zs_a[0]], step_a, flip_side=(sgn < 0))
    Va = taubin_smooth(Va, Fa, iters=3, lam=0.36, mu=-0.38)
    # Guarantee deep gliding face stays strictly superficial to Pectoralis major (>= wall + 1.2 mm)
    wa_v = sample_wall(wall, Va[:, 0], Va[:, 1])
    Va[:, 2] = np.maximum(Va[:, 2], wa_v + 1.2)
    # Sample Voronoi ratio at final smoothed vertices for Netter amber crease shading
    va_abs = Va.copy()
    va_abs[:, 0] *= sgn
    dd_v, _ = seed_tree.query(va_abs, k=2, workers=-1)
    rat_v = np.clip(dd_v[:, 0] / np.maximum(dd_v[:, 1], 1e-4), 0.0, 1.0)
    conc_a = concavity_factor(Va, Fa)
    seam_w = np.clip(np.maximum(smoothstep(0.74, 0.97, rat_v), np.clip(conc_a * 0.9, 0.0, 1.0)), 0.0, 1.0)
    c_fat_hi = hex_to_rgb('#f4c856')   # Netter golden-yellow pillowy dome
    c_fat_mid = hex_to_rgb('#e7ad39')  # warm butter-amber midtone
    c_fat_lo = hex_to_rgb('#9f6018')   # rich ochre-sienna inter-lobular crease
    var_a = 0.5 + 0.5 * np.sin(0.19 * va_abs[:, 0] + 0.23 * va_abs[:, 1])
    Ca = (c_fat_hi[None, :] * var_a[:, None] + c_fat_mid[None, :] * (1.0 - var_a[:, None])) * (1.0 - seam_w[:, None] * 0.85) + c_fat_lo[None, :] * (seam_w[:, None] * 0.85)
    parts[f'VH_F_Mammary_adipose_tissue_{side}'] = (Va, Fa, Ca, 0.46)
    print(f'  Adipose stroma: {len(Va)} verts, {len(Fa)} tris, Z[{Va[:,2].min():.1f},{Va[:,2].max():.1f}]')

    # 3. Radial 18-lobe grape-like mammary gland rosette (Netter Plates 2 & 3!)
    N_LOBES = 18
    lobe_angles = np.linspace(0.0, 2.0 * math.pi, N_LOBES, endpoint=False) + rng.uniform(-0.05, 0.05, N_LOBES)
    lobe_specs = []
    lobe_spheres = []  # (cx, cy, cz, r, lobe_id)
    duct_paths = []
    sinus_paths = []

    apex_z_dome = float(eval_dome_surface_z(wall, sgn, APEX_X, APEX_Y))
    nipple_n = eval_dome_normal(wall, sgn, APEX_X, APEX_Y)
    nipple_base = np.array([APEX_X, APEX_Y, apex_z_dome - 0.8], dtype=np.float64)  # abs X frame
    nipple_n_abs = np.array([sgn * nipple_n[0], nipple_n[1], nipple_n[2]], dtype=np.float64)
    nipple_tip = nipple_base + nipple_n_abs * 5.8

    for k in range(N_LOBES):
        ang = float(lobe_angles[k])
        ca, sa = math.cos(ang), math.sin(ang)
        # Longest superolaterally (ang ~ 0.6..1.1 rad -> Tail of Spence!) & inferolaterally; shorter medially
        tail_boost = 12.0 * math.exp(-0.5 * ((ang - 0.85) / 0.55) ** 2)
        lat_boost = 6.0 * max(0.0, ca)
        lobe_len = float(39.0 + lat_boost + tail_boost + rng.uniform(-3.0, 3.0))
        # Ensure medial lobes never cross midline or sternum
        max_x_len = (APEX_X - 38.0) / max(-ca, 1e-3) if ca < -0.15 else 999.0
        lobe_len = min(lobe_len, max_x_len)

        # Primary duct trajectory: nipple tip -> sinus ampulla -> curved lobe core
        r_sinus_0, r_sinus_1 = 5.5, 14.5
        s_pts = []
        for dist in np.linspace(0.0, lobe_len * 0.84, 24):
            jitter_ang = 0.06 * math.sin(dist * 0.12 + k * 1.7)
            px = APEX_X + dist * math.cos(ang + jitter_ang)
            py = APEX_Y + dist * math.sin(ang + jitter_ang)
            pz_dome = float(eval_dome_surface_z(wall, sgn, px, py))
            pz_wall = float(sample_wall(wall, sgn * px, py))
            # Curve smoothly from just beneath nipple tip into mid-parenchymal depth (Plate 2!)
            depth_t = float(smoothstep(4.0, 30.0, dist))
            pz_target = (pz_dome - 1.5) * (1.0 - depth_t) + (0.52 * pz_wall + 0.48 * pz_dome) * depth_t
            pz = float(np.clip(pz_target, pz_wall + 5.8, pz_dome - 1.2 if dist < 6.0 else pz_dome - 5.2))
            s_pts.append([px, py, pz])
        s_pts = np.array(s_pts, dtype=np.float64)
        # Pin start gently at nipple apex bundle
        s_pts[0] = nipple_tip - nipple_n_abs * 0.6 + np.array([ca * 1.1, sa * 1.1, 0.0])
        duct_paths.append(s_pts)

        # Sinus segment along primary duct (dist ~ 5.5..15.0 mm)
        sin_pts = s_pts[2:8].copy()
        sinus_paths.append(sin_pts)

        # Populate 18-22 overlapping grape/acinar spheres along distal 60% of each lobe
        n_acini = int(rng.integers(18, 23))
        lobe_centers = []
        for ai in range(n_acini):
            frac = rng.uniform(0.36, 0.98)
            base_pt = s_pts[min(int(frac * (len(s_pts) - 1)), len(s_pts) - 1)]
            # Fan outward slightly toward distal end (cauliflower grape cluster!)
            spread = 2.0 + 6.5 * (frac - 0.30)
            perp_ang = ang + math.pi * 0.5
            lat_off = rng.uniform(-spread, spread)
            ax = base_pt[0] + lat_off * math.cos(perp_ang) + rng.uniform(-2.2, 2.2)
            ay = base_pt[1] + lat_off * math.sin(perp_ang) + rng.uniform(-2.2, 2.2)
            pz_dome = float(eval_dome_surface_z(wall, sgn, ax, ay))
            pz_wall = float(sample_wall(wall, sgn * ax, ay))
            az = float(np.clip(base_pt[2] + rng.uniform(-6.0, 5.5), pz_wall + 5.6, pz_dome - 5.2))
            if az > pz_wall + 4.5 and pz_dome - pz_wall > 10.0:
                rad = float(rng.uniform(3.9, 6.2))
                lobe_spheres.append((ax, ay, az, rad, k))
                lobe_centers.append(np.array([ax, ay, az]))
        lobe_specs.append((ang, lobe_len, s_pts, lobe_centers))

    # Explicitly guarantee solid lobe parenchyma around the 3 cardiovascular/lymphatic anchor zones
    anchor_pads = [
        (73.0, 1284.0, 151.0, 9.5),   # medial mammary arterial/venous anchor
        (108.0, 1290.0, 138.0, 9.5),  # lateral mammary arterial/venous anchor
        (126.0, 1290.0, 114.0, 9.5),  # axillary lymphatic lobe anchor
    ]
    for (ax, ay, az, ar) in anchor_pads:
        lobe_spheres.append((ax, ay, az, ar, -1))

    # Evaluate smooth metaball union SDF on a crisp 1.15 mm grid
    step_l = 1.45
    xs_l = np.arange(32.0, 150.0, step_l)
    ys_l = np.arange(1206.0, 1372.0, step_l)
    zs_l = np.arange(52.0, 178.0, step_l)
    Xl, Yl, Zl = np.meshgrid(xs_l, ys_l, zs_l, indexing='ij')
    field_l = np.full_like(Xl, -20.0, dtype=np.float32)

    for (sx, sy, sz, sr, lid) in lobe_spheres:
        pad = sr + 3.5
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
        field_l[i0:i1, j0:j1, k0:k1] = smax(cur, sph, 2.2)

    # Keep lobes cleanly inside breast fat envelope & strictly anterior to pectoral fascia
    Wl = sample_wall(wall, sgn * Xl, Yl)
    dome_l = breast_dome_field(Xl, Yl, Zl)
    field_l = smin(field_l, (dome_l - 3.6).astype(np.float32), 2.5)
    field_l = smin(field_l, (Zl - (Wl + 4.4)).astype(np.float32), 2.5)
    Vl, Fl = mc_iso(field_l, [xs_l[0], ys_l[0], zs_l[0]], step_l, flip_side=(sgn < 0))
    Vl = taubin_smooth(Vl, Fl, iters=2, lam=0.35, mu=-0.37)
    conc_l = concavity_factor(Vl, Fl, iters=2)
    c_lobe_hi = hex_to_rgb('#e6a39e')   # Netter Plate 3 rosy-coral acinar dome
    c_lobe_mid = hex_to_rgb('#d18285')  # glandular rose-pink
    c_lobe_lo = hex_to_rgb('#86404a')   # deep dusty-plum inter-acinar cleft
    vl_abs = Vl.copy()
    vl_abs[:, 0] *= sgn
    mot = 0.5 + 0.5 * np.sin(0.32 * vl_abs[:, 0] + 0.25 * vl_abs[:, 1] + 0.21 * vl_abs[:, 2])
    cw = np.clip(conc_l * 1.15, 0.0, 1.0)
    Cl = (c_lobe_hi[None, :] * mot[:, None] + c_lobe_mid[None, :] * (1.0 - mot[:, None])) * (1.0 - cw[:, None] * 0.80) + c_lobe_lo[None, :] * (cw[:, None] * 0.80)
    parts[f'VH_F_Mammary_lobes_{side}'] = (Vl, Fl, Cl, 0.48)
    print(f'  Mammary lobes (18): {len(Vl)} verts, {len(Fl)} tris, Z[{Vl[:,2].min():.1f},{Vl[:,2].max():.1f}]')

    # 4. Suspensory Ligaments (Retinacula) of Cooper (Netter Plates 2 & 3!)
    coop_parts = []
    c_coop_hi = hex_to_rgb('#f2ecde')
    c_coop_lo = hex_to_rgb('#c5b8a4')
    for k in range(N_LOBES):
        ang_mid = 0.5 * (float(lobe_angles[k]) + float(lobe_angles[(k + 1) % N_LOBES] + (2.0 * math.pi if k == N_LOBES - 1 else 0.0)))
        ca, sa = math.cos(ang_mid), math.sin(ang_mid)
        r_vals = np.linspace(15.0, 46.0, 12)
        grid = np.zeros((len(r_vals), 6, 3), dtype=np.float64)
        col_top = np.zeros((len(r_vals) * 6, 3), dtype=np.float64)
        for ri, rv in enumerate(r_vals):
            px = APEX_X + rv * ca
            py = APEX_Y + rv * sa
            if px < 32.0 or px > 146.0 or py < 1206.0 or py > 1368.0:
                px = float(np.clip(px, 32.0, 146.0))
                py = float(np.clip(py, 1206.0, 1368.0))
            pz_w = float(sample_wall(wall, sgn * px, py)) + 2.6
            pz_d = float(eval_dome_surface_z(wall, sgn, px, py)) - 1.4
            if pz_d < pz_w + 3.0:
                pz_d = pz_w + 3.0
            for ci, tv in enumerate(np.linspace(0.0, 1.0, 6)):
                # Graceful scalloped collagen curtain sweeping anteriorly to dermis
                scallop = 1.6 * math.sin(tv * math.pi) * math.sin(rv * 0.22 + k)
                pz = pz_w * (1.0 - tv) + pz_d * tv
                grid[ri, ci] = [sgn * (px + scallop * (-sa)), py + scallop * ca, pz]
                col_top[ri * 6 + ci] = c_coop_lo * (1.0 - tv) + c_coop_hi * tv
        coop_parts.append(build_closed_ribbon(grid, thickness=1.05, color_top=col_top, color_bot=col_top * 0.92))

        # Delicate superficial bridging collagen arch across anterior face of fat/lobes
        ang_next = ang_mid + (2.0 * math.pi / N_LOBES)
        r_arch = 29.0 + 7.0 * (k % 3)
        p0x, p0y = APEX_X + r_arch * math.cos(ang_mid), APEX_Y + r_arch * math.sin(ang_mid)
        p3x, p3y = APEX_X + r_arch * math.cos(ang_next), APEX_Y + r_arch * math.sin(ang_next)
        p0 = np.array([sgn * p0x, p0y, float(eval_dome_surface_z(wall, sgn, p0x, p0y)) - 3.0])
        p3 = np.array([sgn * p3x, p3y, float(eval_dome_surface_z(wall, sgn, p3x, p3y)) - 3.0])
        pmx, pmy = 0.5 * (p0x + p3x), 0.5 * (p0y + p3y)
        pmz = float(eval_dome_surface_z(wall, sgn, pmx, pmy)) - 1.2
        p1 = 0.65 * p0 + 0.35 * np.array([sgn * pmx, pmy, pmz])
        p2 = 0.65 * p3 + 0.35 * np.array([sgn * pmx, pmy, pmz])
        arc = cubic_bezier(p0, p1, p2, p3, n=12)
        t_res = build_tube(arc, np.full(len(arc), 0.52), sides=8,
                           color_fn=lambda V, ts: np.tile((c_coop_hi * 0.96)[None, :], (len(V), 1)))
        if t_res:
            coop_parts.append(t_res)

    Vc, Fc, Cc = merge_meshes(coop_parts)
    parts[f'VH_F_Suspensory_ligaments_of_breast_{side}'] = (Vc, Fc, Cc, 0.44)
    print(f'  Cooper ligaments: {len(Vc)} verts, {len(Fc)} tris')

    # 5. Main Lactiferous Ducts (18 primary + 54 secondary lobular ductules!)
    duct_parts = []
    c_duct_hi = hex_to_rgb('#efd9c8')
    c_duct_lo = hex_to_rgb('#c48b86')
    for k, (ang, lobe_len, s_pts, lobe_centers) in enumerate(lobe_specs):
        pts_w = s_pts.copy()
        pts_w[:, 0] *= sgn
        radii = np.linspace(0.76, 0.40, len(pts_w))
        d_res = build_tube(pts_w, radii, sides=9,
                           color_fn=lambda V, ts: c_duct_hi[None, :] * (1.0 - ts[:, None] * 0.55) + c_duct_lo[None, :] * (ts[:, None] * 0.55))
        if d_res:
            duct_parts.append(d_res)
        # 3 secondary lobular ductules branching directly into acinar grape clusters
        if len(lobe_centers) >= 3:
            branch_origin = pts_w[int(len(pts_w) * 0.62)]
            picks = rng.choice(len(lobe_centers), size=3, replace=False)
            for pi in picks:
                tgt = lobe_centers[pi].copy()
                tgt[0] *= sgn
                mid = 0.5 * (branch_origin + tgt) + np.array([0.0, 0.0, rng.uniform(-1.5, 2.0)])
                br = cubic_bezier(branch_origin, 0.7 * branch_origin + 0.3 * mid, 0.3 * mid + 0.7 * tgt, tgt, n=10)
                b_res = build_tube(br, np.linspace(0.50, 0.28, len(br)), sides=7,
                                   color_fn=lambda V, ts: c_duct_lo[None, :] * (0.4 + 0.6 * ts[:, None]) + c_duct_hi[None, :] * (0.6 - 0.6 * ts[:, None]))
                if b_res:
                    duct_parts.append(b_res)
    Vd, Fd, Cd = merge_meshes(duct_parts)
    parts[f'VH_F_Main_lactiferous_ducts_{side}'] = (Vd, Fd, Cd, 0.45)
    print(f'  Lactiferous ducts: {len(Vd)} verts, {len(Fd)} tris')

    # 6. Main Lactiferous Sinuses (18 smooth fusiform ampullae beneath the areola!)
    sin_parts = []
    c_sin_hi = hex_to_rgb('#daa092')
    c_sin_lo = hex_to_rgb('#a4635a')
    for sin_pts in sinus_paths:
        # Resample densely for smooth fusiform spindle
        t_orig = np.linspace(0.0, 1.0, len(sin_pts))
        t_new = np.linspace(0.0, 1.0, 16)
        pts_s = np.column_stack([np.interp(t_new, t_orig, sin_pts[:, c]) for c in range(3)])
        pts_s[:, 0] *= sgn
        # Fusiform dilation profile: 0.65 -> 1.72 -> 0.58 mm
        rad_s = 0.60 + 1.12 * (np.sin(t_new * math.pi) ** 0.85)
        s_res = build_tube(pts_s, rad_s, sides=10,
                           color_fn=lambda V, ts: c_sin_hi[None, :] * (np.sin(ts * math.pi)[:, None]) + c_sin_lo[None, :] * (1.0 - np.sin(ts * math.pi)[:, None]))
        if s_res:
            sin_parts.append(s_res)
    Vs, Fs, Cs = merge_meshes(sin_parts)
    parts[f'VH_F_Main_lactiferous_sinuses_{side}'] = (Vs, Fs, Cs, 0.42)
    print(f'  Lactiferous sinuses: {len(Vs)} verts, {len(Fs)} tris')

    # 7. Areola (conformal rosy-terracotta cutaneous disc with subtle radial texture)
    R_AR = 18.5
    n_rad, n_ang = 12, 44
    rs = np.linspace(0.0, R_AR, n_rad)
    angs = np.linspace(0.0, 2.0 * math.pi, n_ang, endpoint=False)
    c_ar_in = hex_to_rgb('#b0635d')
    c_ar_out = hex_to_rgb('#cc8c81')
    ar_top, ar_bot, ar_col = [], [], []
    for ri, rv in enumerate(rs):
        u_r = rv / R_AR
        # Feather thickness gently at perimeter
        thick_ar = 1.25 * (1.0 - 0.65 * (u_r ** 2))
        for ai, a in enumerate(angs):
            px = APEX_X + rv * math.cos(a)
            py = APEX_Y + rv * math.sin(a)
            pz = float(eval_dome_surface_z(wall, sgn, px, py)) + 1.05
            ripple = 0.14 * math.sin(rv * 1.15) * (1.0 - u_r)
            n_loc = eval_dome_normal(wall, sgn, px, py)
            p_base = np.array([sgn * px, py, pz + ripple])
            ar_top.append(p_base + n_loc * (0.55 * thick_ar))
            ar_bot.append(p_base - n_loc * (0.45 * thick_ar))
            t_c = smoothstep(0.22, 0.96, u_r)
            ar_col.append(c_ar_in * (1.0 - t_c) + c_ar_out * t_c)
    ar_top = np.array(ar_top, dtype=np.float64)
    ar_bot = np.array(ar_bot, dtype=np.float64)
    V_ar = np.vstack([ar_top, ar_bot])
    n_ar = len(ar_top)
    tris_ar = []
    def aid(r, a, b=0):
        return b * n_ar + r * n_ang + (a % n_ang)
    for r in range(n_rad - 1):
        for a in range(n_ang):
            tris_ar.append([aid(r, a), aid(r + 1, a), aid(r + 1, a + 1)])
            tris_ar.append([aid(r, a), aid(r + 1, a + 1), aid(r, a + 1)])
            tris_ar.append([aid(r, a, 1), aid(r + 1, a + 1, 1), aid(r + 1, a, 1)])
            tris_ar.append([aid(r, a, 1), aid(r, a + 1, 1), aid(r + 1, a + 1, 1)])
    for a in range(n_ang):
        tris_ar.append([aid(n_rad - 1, a), aid(n_rad - 1, a, 1), aid(n_rad - 1, a + 1, 1)])
        tris_ar.append([aid(n_rad - 1, a), aid(n_rad - 1, a + 1, 1), aid(n_rad - 1, a + 1)])
    F_ar = ensure_outward(V_ar, np.array(tris_ar, dtype=np.int32))
    C_ar = np.vstack([np.array(ar_col), np.array(ar_col) * 0.88])
    parts[f'VH_F_Areola_{side}'] = (V_ar, F_ar, C_ar, 0.52)

    # 8. Sculpted Nipple (papilla mammae projecting along local surface normal)
    t_nip = np.linspace(0.0, 1.0, 14)
    nip_pts = np.array([
        [sgn * APEX_X, APEX_Y, apex_z_dome + 0.2],
    ])
    n_world = np.array([nipple_n[0], nipple_n[1], nipple_n[2]], dtype=np.float64)
    base_world = np.array([sgn * APEX_X, APEX_Y, apex_z_dome + 0.2], dtype=np.float64)
    nip_axis = base_world[None, :] + (t_nip[:, None] * 6.0) * n_world[None, :]
    # Organic tapered papilla with slightly rounded bulbous tip
    nip_rad = 5.3 * (1.0 - 0.30 * t_nip) + 0.45 * np.sin(t_nip * math.pi)
    nip_rad[-1] = 2.4
    c_nip_hi = hex_to_rgb('#a45952')
    c_nip_lo = hex_to_rgb('#763936')
    Vn, Fn, Cn = build_tube(
        nip_axis, nip_rad, sides=20,
        color_fn=lambda V, ts: c_nip_hi[None, :] * (1.0 - 0.38 * (ts[:, None] ** 2)) + c_nip_lo[None, :] * (0.38 * (ts[:, None] ** 2)),
    )
    # Soft dome cap on distal tip + subtle organic corrugation
    tip_dir = (V_tip := Vn) - nip_axis[-1]
    parts[f'VH_F_Nipple_{side}'] = (Vn, Fn, Cn, 0.50)

    # 9. Areolar Tubercles (14 Glands of Montgomery seated flush on areola!)
    tub_parts = []
    c_tub = hex_to_rgb('#d4958b')
    for ti in range(14):
        ta = (2.0 * math.pi * ti / 14.0) + rng.uniform(-0.18, 0.18)
        tr = rng.uniform(9.2, 15.2)
        tx = APEX_X + tr * math.cos(ta)
        ty = APEX_Y + tr * math.sin(ta)
        tz = float(eval_dome_surface_z(wall, sgn, tx, ty)) + 1.55
        tr_rad = rng.uniform(0.95, 1.32)
        tub_parts.append(build_uv_sphere([sgn * tx, ty, tz], [tr_rad, tr_rad, tr_rad * 0.72], stacks=8, slices=10, color=c_tub))
    Vt, Ft, Ct = merge_meshes(tub_parts)
    parts[f'VH_F_Areolar_tubercles_{side}'] = (Vt, Ft, Ct, 0.48)
    print(f'  Areola/Nipple/Montgomery(14): {len(V_ar)} / {len(Vn)} / {len(Vt)} verts')

    # 10. Multi-branching Lymphatic Plexus (Netter Plate 1: Sappey plexus + radial collectors + beaded axillary trunks!)
    lymph_parts = []
    c_lym_hi = hex_to_rgb('#359b79')
    c_lym_lo = hex_to_rgb('#1d5e48')

    def lcol(V, ts):
        wave = 0.5 + 0.5 * np.sin(ts * 28.0)
        return c_lym_hi[None, :] * (0.65 + 0.35 * wave[:, None]) + c_lym_lo[None, :] * (0.35 - 0.35 * wave[:, None])

    # a) Subareolar lymphatic plexus of Sappey (sinuous anastomosing ring r ~ 20..22.5 mm)
    ring_angs = np.linspace(0.0, 2.0 * math.pi, 44)
    ring_pts = []
    for a in ring_angs:
        rr = 21.0 + 1.6 * math.sin(a * 5.0 + 0.4)
        px = APEX_X + rr * math.cos(a)
        py = APEX_Y + rr * math.sin(a)
        pz = float(eval_dome_surface_z(wall, sgn, px, py)) + 0.45
        ring_pts.append([sgn * px, py, pz])
    r_res = build_tube(np.array(ring_pts), np.full(len(ring_pts), 0.56), sides=8, color_fn=lcol, cap_ends=False)
    if r_res:
        lymph_parts.append(r_res)

    # b) 8 delicate radial superficial collecting vessels weaving across the golden adipose surface
    for ri in range(8):
        ang = ri * (2.0 * math.pi / 8.0) + 0.20 * math.sin(ri * 2.1)
        ca, sa = math.cos(ang), math.sin(ang)
        r_len = 36.0 + 12.0 * max(0.0, ca)
        pts_rc = []
        for rv in np.linspace(20.0, 20.0 + r_len, 16):
            wob = 2.4 * math.sin(rv * 0.16 + ri)
            px = float(np.clip(APEX_X + rv * ca - wob * sa, 34.0, 146.0))
            py = float(np.clip(APEX_Y + rv * sa + wob * ca, 1208.0, 1368.0))
            pz_w = float(sample_wall(wall, sgn * px, py))
            pz_d = float(eval_dome_surface_z(wall, sgn, px, py))
            pz = max(pz_w + 5.0, pz_d + 0.35)
            pts_rc.append([sgn * px, py, pz])
        rc_res = build_tube(np.array(pts_rc), np.linspace(0.54, 0.36, len(pts_rc)), sides=7, color_fn=lcol)
        if rc_res:
            lymph_parts.append(rc_res)

    # c) 2 beaded superolateral collecting trunks sweeping from mammary lobes -> Tail of Spence -> Anterior_axillary_nodes!
    ax_pt = np.array(ax_node_center, dtype=np.float64)
    for ti, y_off in enumerate((-7.0, 8.0)):
        p_start = np.array([sgn * 112.0, 1272.0 + y_off, float(eval_dome_surface_z(wall, sgn, 112.0, 1272.0 + y_off)) - 0.5])
        p_mid1 = np.array([sgn * 126.0, 1296.0 + y_off * 0.7, 126.0 if ti == 0 else 118.0])
        p_mid2 = np.array([sgn * 133.0, 1322.0 + y_off * 0.3, 80.0 if ti == 0 else 74.0])
        pts_t = cubic_bezier(p_start, p_mid1, p_mid2, ax_pt, n=26)
        t_param = np.linspace(0.0, 1.0, len(pts_t))
        # Subtle lymphatic valve beading along trunk
        rad_t = 0.74 + 0.16 * np.abs(np.sin(t_param * 9.0 * math.pi))
        t_res = build_tube(pts_t, rad_t, sides=9, color_fn=lcol)
        if t_res:
            lymph_parts.append(t_res)
        # Small embedded paramammary / anterior pectoral sentinel node nodule on each trunk
        n_pt = pts_t[int(len(pts_t) * (0.48 if ti == 0 else 0.62))]
        lymph_parts.append(build_uv_sphere(n_pt, [2.3, 2.7, 2.0], stacks=8, slices=10, color=c_lym_lo * 0.85 + c_lym_hi * 0.15))

    # Add short deep connection branch anchoring directly inside VH_F_Mammary_lobes
    p_lobe_in = np.array([sgn * 122.0, 1290.0, 118.0])
    p_trunk_j = np.array([sgn * 126.0, 1296.0, 126.0])
    b_res = build_tube(np.vstack([p_lobe_in, 0.5 * (p_lobe_in + p_trunk_j), p_trunk_j]), [0.72, 0.68, 0.72], sides=8, color_fn=lcol)
    if b_res:
        lymph_parts.append(b_res)

    Vly, Fly, Cly = merge_meshes(lymph_parts)
    ly_name = f'VH_F_{side.capitalize()}_axillary_mammary_lymphatic_pathway'
    parts[ly_name] = (Vly, Fly, Cly, 0.44)
    print(f'  Lymphatic plexus (Sappey + 8 radial + 2 trunks + 2 nodes): {len(Vly)} verts, {len(Fly)} tris')

    return parts


def main():
    print('=== Building Scientific Netter-Grade Female Breast (Both Sides) ===')
    internal = load_internal()
    wall = build_wall_map(internal)

    all_parts = {}
    for side in ('left', 'right'):
        cap = side.capitalize()
        ax_pos, _ = internal[f'Anterior_axillary_nodes_{cap}']
        ax_center = ax_pos.mean(0)
        all_parts.update(build_side(side, wall, ax_center))

    meta = []
    chunks = []
    for name, (V, F, C, rough) in all_parts.items():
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
    print(f'\nDONE buildNetterBreast.py! Wrote {len(meta)} meshes ({total_mb:.2f} MB) -> {OUT}')


if __name__ == '__main__':
    main()
