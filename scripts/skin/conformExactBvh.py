"""
Iterative exact-BVH smooth Gaussian clearance refiner.
Reads .cache/mh-female/out/collisions.json (from scripts/skin/checkSurfaceFast.mjs),
applies silky-smooth localized Gaussian outward normal pushes ONLY around exact
colliding triangles (keeping face/eyelids crisp & zero cellulite bumps!), and
rewrites skin_data.bin for immediate Draco re-packing.
"""
import json
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix, diags

BASE = Path('.cache/mh-female')
OUT = BASE / 'out'


def vertex_normals(P, T):
    N = np.zeros_like(P, dtype=np.float64)
    p0, p1, p2 = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    for j in range(3):
        np.add.at(N, T[:, j], fn)
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    return N / np.maximum(ln, 1e-10)


def main():
    col = json.loads((OUT / 'collisions.json').read_text())
    pts = np.array(col['points'], dtype=np.float64)
    if len(pts) == 0:
        print('ZERO collisions!')
        return

    V_sub = np.load(OUT / 'V_sub.npy')
    UV_sub = np.load(OUT / 'UV_sub.npy')
    T_v = np.load(OUT / 'T_v.npy')
    T_uv = np.load(OUT / 'T_uv.npy')
    N_sub = vertex_normals(V_sub, T_v)

    # Sparse adjacency for smooth blending
    rows = np.concatenate([T_v[:, 0], T_v[:, 1], T_v[:, 2], T_v[:, 1], T_v[:, 2], T_v[:, 0]])
    cols = np.concatenate([T_v[:, 1], T_v[:, 2], T_v[:, 0], T_v[:, 0], T_v[:, 1], T_v[:, 2]])
    A = coo_matrix((np.ones(len(rows), dtype=np.float32), (rows, cols)), shape=(len(V_sub), len(V_sub))).tocsr()
    A.data[:] = 1.0
    A_norm = diags(1.0 / np.maximum(np.asarray(A.sum(1)).ravel(), 1.0)) @ A

    # Build skin KDTree & compute smooth Gaussian push field around every colliding point
    s_tree = cKDTree(V_sub)
    push = np.zeros(len(V_sub), dtype=np.float64)

    # Query each colliding point's local radius based on anatomical zone
    # (wider on torso/thighs/breasts for silky curves, tighter on hands/feet/ears!)
    for p in pts:
        x, y, z = p
        if y > 1520.0:
            # Head: keep push super gentle around nose/jaw/scalp, never wreck eyelids!
            if 1612.0 < y < 1642.0 and 16.0 < abs(x) < 48.0 and z > 66.0:
                continue
            r, sigma, min_push = 14.0, 7.0, 1.5
        elif abs(x) >= 180.0 and y < 900.0:
            r, sigma, min_push = 12.0, 5.5, 2.0
        elif y < 130.0:
            r, sigma, min_push = 12.0, 5.5, 2.0
        elif abs(x) >= 165.0:
            r, sigma, min_push = 20.0, 10.0, 2.4
        else:
            r, sigma, min_push = 28.0, 14.0, 2.8

        nbrs = s_tree.query_ball_point(p, r)
        if not nbrs:
            continue
        nbrs = np.array(nbrs, dtype=np.int32)
        d = np.linalg.norm(V_sub[nbrs] - p[None, :], axis=1)
        signed = np.einsum('ij,ij->i', p[None, :] - V_sub[nbrs], N_sub[nbrs])
        # Outward need only where point pokes past or touches skin
        need = np.clip(np.maximum(signed + min_push, min_push * 0.7), 0.0, 10.0)
        g = np.exp(-0.5 * (d / sigma) ** 2) * need
        np.maximum.at(push, nbrs, g)

    # Light smoothing of push field so silhouette remains silky-smooth!
    sp = push.copy()
    for _ in range(3):
        sp = np.maximum(push * 0.90, A_norm @ sp)
    V_sub += N_sub * sp[:, None]
    np.save(OUT / 'V_sub.npy', V_sub)

    # Recompute welded normals & subtle AO, and re-export skin_data.bin keeping exact 248 labels!
    skin_meta = json.loads((OUT / 'skin_meta.json').read_text())
    old_data = (OUT / 'skin_data.bin').read_bytes()
    # We must preserve exact region triangle assignment — save/load face_lbl.npy in main script,
    # OR simply update positions & normals in-place inside skin_data.bin by matching nearest V_sub_old!
    old_V_sub = np.load(OUT / 'V_sub_prev.npy')
    N_new = vertex_normals(V_sub, T_v)
    concavity = np.clip(-np.einsum('ij,ij->i', V_sub - (A_norm @ V_sub), N_new), -0.5, 4.0)
    ao = np.clip(1.0 - 0.042 * np.maximum(concavity, 0.0), 0.85, 1.0)
    ao_rgb = np.uint8(np.rint(np.repeat(ao[:, None], 3, axis=1) * 255.0))

    old_tree = cKDTree(old_V_sub)
    out_chunks = []
    off = 0
    for m in skin_meta:
        vc, ic = m['vertCount'], m['idxCount']
        pos_old = np.frombuffer(old_data, dtype=np.float32, count=vc * 3, offset=off).reshape(-1, 3); off += vc * 12
        off += vc * 12  # old nrm
        uv = old_data[off:off + vc * 8]; off += vc * 8
        off += vc * 3  # old col
        idx = old_data[off:off + ic * 4]; off += ic * 4
        _, vi = old_tree.query(pos_old, k=1)
        out_chunks.extend([
            V_sub[vi].astype(np.float32).tobytes(),
            N_new[vi].astype(np.float32).tobytes(),
            uv,
            ao_rgb[vi].tobytes(),
            idx,
        ])
    (OUT / 'skin_data.bin').write_bytes(b''.join(out_chunks))
    np.save(OUT / 'V_sub_prev.npy', V_sub)
    print(f'Refined skin around {len(pts)} exact BVH hit points (max push={sp.max():.2f} mm, affected={(sp>0.1).sum()} verts)')


if __name__ == '__main__':
    main()
