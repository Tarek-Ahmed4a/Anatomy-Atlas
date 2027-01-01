"""Build the illustrative atlas surface from the pinned, fitted Preview 6 GLB.

See FEMALE_PREVIEW.md. Coordinates use the Z-Anatomy local frame. The eye
illustration has no independent anatomical IDs. Only the original structures
in the nervous system are used for dissection.
"""

import hashlib, io, json, struct, sys
from pathlib import Path
import DracoPy as dr
from PIL import Image
import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.spatial import cKDTree


def read(f):
    b = open(f, "rb").read()
    n = int.from_bytes(b[12:16], "little")
    return json.loads(b[20 : 20 + n]), b[28 + n :]


def dump(d, b, path):
    d["buffers"] = [dict(byteLength=len(b))]
    meta = json.dumps(d, separators=(",", ":")).encode()
    meta += b" " * (-len(meta) % 4)
    open(path, "wb").write(
        struct.pack("<4sIII4s", b"glTF", 2, 28 + len(meta) + len(b), len(meta), b"JSON")
        + meta
        + struct.pack("<I4s", len(b), b"BIN\0")
        + b
    )


K = "KHR_draco_mesh_compression"


def parts(file):
    d, b = read(file)
    for node in d["nodes"]:
        if "mesh" not in node:
            continue
        for p in d["meshes"][node["mesh"]]["primitives"]:
            v = d["bufferViews"][p["extensions"][K]["bufferView"]]
            o = v.get("byteOffset", 0)
            m = dr.decode(b[o : o + v["byteLength"]])
            pts = m.points.astype(float)
            if "scale" in node:
                pts = pts / 32767 * node["scale"] + node["translation"]
            assert "rotation" not in node
            yield node["name"], pts, m.normals, m.colors, m.faces


def norm(x):
    return np.linalg.norm(x, axis=1)


def unit(x):
    return x / np.maximum(norm(x), 1e-9)[:, None]


def bell(x):
    x = x.clip(0, 1)
    return x * x * (3 - 2 * x)


def normals(q):
    tri = np.cross(q[F[:, 1]] - q[F[:, 0]], q[F[:, 2]] - q[F[:, 0]])
    return unit(
        np.stack(
            [
                sum(np.bincount(F[:, j], tri[:, k], minlength=num) for j in range(3))
                for k in range(3)
            ],
            1,
        )
    )


def graph(p):
    a, b = F.ravel(), F[:, [1, 2, 0]].ravel()
    lengths = norm(p[a] - p[b])
    w = 1 / np.maximum(lengths, 0.06)
    A = coo_matrix((w, (a, b)), shape=(num, num)).tocsr()
    A = A + A.T
    A = diags(1 / np.maximum(1.0e-8, np.asarray(A.sum(1)).ravel())) @ A
    return A


def blur(A, n, it):
    for _ in range(it):
        n = A @ n
    return n


def smooth(x):
    a = np.clip(x, 0, 1)
    return a * a * (3 - 2 * a)


def subdivide_face(v, t):
    a, b = t[:, [0, 1, 2]].ravel(), t[:, [1, 2, 0]].ravel()
    x, y, z = ((v[a, :3] + v[b, :3]) * 0.5).T
    x = abs(x)
    length = np.linalg.norm(v[a, :3] - v[b, :3], axis=1)
    sel = (z > 5.9) & (
        (((abs(x - 3.1) < 1.96) & (abs(y - 159.1) < 0.97)) & (length > 0.050))
        | ((abs(x - 3.05) < 2.15) & (abs(y - 161.1) < 0.8) & (length > 0.085))
        | ((x < 2.12) & (abs(y - 152.75) < 0.7) & (length > 0.081))
    )
    if not np.any(sel):
        return v, t
    uv = np.sort(np.stack([a[sel], b[sel]], 1), axis=1)
    unique, ids = np.unique(uv, axis=0, return_inverse=True)
    mids = np.full(len(a), -1)
    mids[sel] = len(v) + ids
    mids = mids.reshape(-1, 3)
    v = np.vstack([v, v[unique].mean(1)])
    key = (mids >= 0) @ [1, 2, 4]
    out = [t[key == 0]]
    for k in range(1, 8):
        if not np.any(key == k):
            continue
        r = {1: 0, 2: 1, 4: 2, 3: 0, 6: 1, 5: 2, 7: 0}[k]
        A, B, C = np.roll(t[key == k], -r, axis=1).T
        U, V, W = np.roll(mids[key == k], -r, axis=1).T
        if k == 7:
            tri = [[A, U, W], [U, B, V], [W, V, C], [U, V, W]]
        elif k in [1, 2, 4]:
            tri = [[A, U, C], [U, B, C]]
        else:
            tri = [[A, U, C], [U, B, V], [U, V, C]]
        out.extend([np.array(q).T for q in tri])
    return v, np.vstack(out)


def G(v, h):
    return np.exp(-((v / h) ** 2))


def sculpt(v):
    x, y, z = v[:, :3].T
    u = abs(x)
    f = smooth((z - 5.95) / 1.0)
    c = v[:, 6:9]

    def tint(level, value):
        a = np.clip(f * level, 0, 1)[:, None]
        c[:] = c * (1 - a) + np.array(value) * a

    # Stylised anterior relief follows centres of the atlas corneas
    h = u - 3.10
    k = h / 1.44
    y0 = 159.075 + 0.083 * k
    dy = y - y0
    edge = np.clip(1 - k * k, 0.0, 1.0) ** 0.76
    top = (0.435 - 0.063 * k) * edge
    bot = -0.388 * edge
    inside = smooth((1 - abs(k)) / 0.075)
    dist = np.minimum(top - dy, dy - bot)
    fade = smooth((2.03 - abs(h)) / 0.45) * smooth((1.12 - abs(dy)) / 0.58)
    tint(fade, [162, 114, 88])
    tint(0.29 * G(dy - 0.66, 0.44) * G(h, 1.2), [64, 30, 24])
    tint(0.25 * G(dy - top - 0.25, 0.066) * inside, [65, 29, 24])
    tint(0.38 * G(dy - bot + 0.080, 0.064) * inside, [215, 148, 104])
    tint(0.86 * G(dy - bot, 0.064) * inside, [65, 31, 24])
    tint(0.97 * G(dy - top - 0.015, 0.091) * inside, [19, 10, 8])
    eye = inside * smooth((dist + 0.016) / 0.054)
    tint(eye, [181, 169, 151])
    tint(eye * (0.42 * G(dy - top, 0.22) + 0.53 * G(abs(h) - 1.38, 0.3)), [96, 58, 44])
    r = np.hypot(h, dy - 0.072)
    tint(eye * smooth((0.61 - r) / 0.052), [12, 10, 9])
    tint(eye * smooth((0.52 - r) / 0.045), [55, 32, 15])
    tint(eye * G(r - 0.34, 0.117) * smooth((0.07 - dy) / 0.27), [104, 62, 29])
    tint(eye * smooth((0.26 - r) / 0.04), [4, 4, 5])
    tint(eye * G(np.hypot(h + 0.15 * np.sign(x), dy - 0.205), 0.081), [255, 251, 225])
    tint(0.95 * inside * G(dy - top, 0.052), [22, 11, 9])
    arch = 160.96 + 0.055 * h - 0.115 * (h - 0.3) ** 2
    brow = smooth((u - 1.10) / 0.51) * smooth((5.25 - u) / 0.95)
    tint(0.93 * G(y - 161.39, 0.94) * smooth((2.58 - abs(h)) / 0.82), [171, 123, 96])
    tint(0.30 * G(y - arch, 0.235) * brow, [87, 49, 31])
    tint(
        0.90 * brow * smooth((0.242 - 0.032 * h - abs(y - arch)) / 0.164), [34, 19, 14]
    )
    lip = (
        152.67
        + 0.055 * G(u - 0.52, 0.34)
        - 0.032 * G(u, 0.29)
        + 0.065 * G(u - 1.71, 0.49)
    )
    tint(0.34 * G(y - lip, 0.35) * smooth((2.0 - u) / 0.55), [147, 53, 41])
    tint(0.84 * G(y - lip, 0.062) * smooth((1.97 - u) / 0.48), [38, 10, 9])
    # Rise toward the centre of the eye. Shape the two lid rims separately.
    r2 = (h / 1.63) ** 2 + (dy / 0.99) ** 2
    dz = (
        0.285 * np.maximum(0, 1 - r2) ** 2
        + 0.081 * inside * G(dy - top, 0.12)
        + 0.052 * inside * G(dy - bot, 0.13)
    )
    dz += 0.084 * G(r, 0.47)
    return f * dz


def face(v, t):
    for k in range(3):
        v, t = subdivide_face(v, t)
    before = v[:, :3].copy()
    v[:, 2] += sculpt(v)

    def area(p):
        g = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
        return np.stack(
            [
                sum(np.bincount(t[:, j], g[:, k], minlength=len(p)) for j in range(3))
                for k in range(3)
            ],
            1,
        )

    def unit(a):
        return a / np.maximum(1e-10, np.linalg.norm(a, axis=1)[:, None])

    v[:, 3:6] = unit(v[:, 3:6] + 0.83 * (unit(area(v[:, :3])) - unit(area(before))))
    return v, t


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: surface_study.py INPUT.glb OUTPUT.glb")
    source, output = map(Path, sys.argv[1:])
    if (
        hashlib.sha256(source.read_bytes()).hexdigest()
        != "42e529d77ac153fd8dad9e6e4d4a16c53d2d55d427fd622e99da5b111bbc89ac"
    ):
        raise ValueError("Expected the atlas skin from revision 5fcb9bc")
    layers = list(parts(source))
    v = np.vstack([row[1] for row in layers])
    # Weld regional seams at the precision of the source only during fairing.
    parent = np.arange(len(v))
    for a, b in cKDTree(v).query_pairs(0.000035, output_type="ndarray"):
        parent[max(a, b)] = min(a, b, parent[a], parent[b])
    for _ in range(6):
        parent = parent[parent]
    ix, iv = np.unique(parent, return_inverse=True)
    num = len(ix)
    pos = 0
    faces = []
    for name, pts, _, _, indices in layers:
        faces.append(indices + pos)
        pos += len(pts)
    F = iv[np.vstack(faces)]
    assert not (np.diff(np.sort(F, axis=1)) == 0).any()
    original = v[ix]
    p = original.copy()
    n = np.vstack([row[2] for row in layers])[ix].astype(float)
    c = np.vstack([row[3] for row in layers])[ix].astype(float)
    x, y, z = p.T
    x = x.copy()
    u = abs(x)
    # Pin the central attachment and retain an envelope above gluteus and hamstring.
    rear = (
        bell((-z - 2) / 4.4)
        * bell((18 - u) / 4)
        * bell((y - 62) / 7)
        * bell((100 - y) / 8)
    )
    split = 1 - G(u, 1.48)
    fold = 74.4 + 0.020 * (u - 5.3) ** 2 - 0.10 * (u - 5.3)
    w = G(u - 6.95, 7.3) * split * rear
    margin = bell((y - fold + 0.8) / 4.5)
    volume = (1.74 * G(y - 80, 7.9) + 0.51 * G(y - 77.7, 4)) * margin
    thigh = 0.55 * G(y - 69, 4.1) * bell((fold - y + 0.35) / 2.8)
    depth = (volume + thigh) * w
    depth += 0.39 * G(y - 81, 6) * G(u - 2.3, 1.95) * rear * split
    p[:, 2] -= depth
    # Smooth the field of displaced normals, keep fine curvature of the fold.
    A = graph(p)
    gradient = normals(p) - normals(original)
    n[:] = unit(n + blur(A, gradient, 5) * 0.72 + blur(A, gradient, 15) * 0.28)
    c[:] *= (
        1
        - 0.19 * rear * G(y - fold, 0.67) * G(u - 5.5, 6.4)
        - 0.115 * rear * G(u, 0.91) * G(y - 81, 6.2)
    )[:, None]
    p = p[iv]
    n = n[iv]
    c = c[iv]
    d, b = read(source)
    blob = bytearray()
    at = 0

    def buffer(data):
        offset = len(blob)
        blob.extend(data)
        blob.extend(b"\0" * (-len(blob) % 4))
        return dict(buffer=0, byteOffset=offset, byteLength=len(data))

    for j, node in enumerate(d["nodes"]):
        prim = d["meshes"][node["mesh"]]["primitives"][0]
        ext = prim["extensions"][K]
        v = d["bufferViews"][ext["bufferView"]]
        offset = v.get("byteOffset", 0)
        M = dr.decode(b[offset : offset + v["byteLength"]])
        N = len(M.points)
        sl = slice(at, at + N)
        at += N
        vs = np.column_stack([p[sl], n[sl], c[sl]])
        t = M.faces.astype(int)
        if np.any(
            (vs[:, 1] > 150) & (vs[:, 1] < 164) & (vs[:, 2] > 5) & (abs(vs[:, 0]) < 6)
        ):
            vs, t = face(vs, t)
        # Warm, matte teaching palette. Preserve the existing pigmentation.
        vs[:, 6:9] *= [0.98, 0.894, 0.872]
        v = vs[:, :3].copy()
        fn = t.astype("u4")
        # Per-region boundary distance for the highlight and gloss mask.
        e = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
        keys, cnt = np.unique(e[:, 0] * len(v) + e[:, 1], return_counts=True)
        boundary = np.unique(
            np.hstack([keys[cnt == 1] // len(v), keys[cnt == 1] % len(v)])
        )
        dist = (
            cKDTree(v[boundary]).query(v)[0] if len(boundary) > 0 else np.ones(len(v))
        )
        fade = smooth(dist / 0.55)
        if fade.max() < 0.75:
            fade = smooth(dist / max(0.04, dist.max()))
        X, Y, Z = v.T
        glow = np.exp(
            -(((abs(X) - 3.1) / 1.15) ** 4) - ((Y - 159.1) / 0.46) ** 4
        ) * smooth((Z - 6))
        rough = (
            0.82
            - 0.52 * glow
            - 0.075 * np.exp(-(((Y - 152.68) / 0.52) ** 2)) * smooth((Z - 6))
        )
        uv = np.column_stack([fade, rough])
        step = 1 / 65536.0
        data = dr.encode(
            v,
            fn,
            colors=np.clip(np.round(vs[:, 6:9]), 0, 255).astype("u1"),
            normals=vs[:, 3:6].copy(),
            tex_coord=uv,
            tex_coord_quantization_bits=10,
            quantization_bits=22,
            quantization_origin=(np.floor(v.min(0) / step) * step).tolist(),
            quantization_range=(2**22 - 1) * step,
            normal_quantization_bits=13,
            compression_level=7,
        )
        new = dr.decode(data)
        assert len(new.faces) == len(t)
        assert len(new.points) < 65536
        prim["attributes"]["TEXCOORD_0"] = len(d["accessors"])
        d["accessors"].append(
            dict(type="VEC2", componentType=5126, count=len(new.points))
        )
        for key, ind in prim["attributes"].items():
            d["accessors"][ind]["count"] = len(new.points)
        d["accessors"][prim["indices"]]["count"] = 3 * len(t)
        ext["attributes"] = {
            ["POSITION", "NORMAL", "COLOR_0", "TEXCOORD_0"][
                attr["attribute_type"]
            ]: attr["unique_id"]
            for attr in new.attributes
        }
        acc = d["accessors"][prim["attributes"]["POSITION"]]
        acc.update(min=new.points.min(0).tolist(), max=new.points.max(0).tolist())
        d["bufferViews"][ext["bufferView"]].update(buffer(data))

    d["samplers"] = [dict(magFilter=9729, minFilter=9729, wrapS=33071, wrapT=33071)]
    d["images"] = []
    d["textures"] = []
    for k, pixels in enumerate(
        [
            np.tile(np.linspace(0, 1, 64) ** 0.4545, (2, 1)),
            np.tile(np.linspace(0, 1, 64)[:, None], (1, 2)),
        ]
    ):
        out = io.BytesIO()
        Image.fromarray((pixels * 255).round().astype("u1")).save(out, format="PNG")
        d["images"].append(dict(bufferView=len(d["bufferViews"]), mimeType="image/png"))
        d["bufferViews"].append(buffer(out.getvalue()))
        d["textures"].append(dict(sampler=0, source=k))
    d["materials"][0].update(emissiveTexture=dict(index=0), emissiveFactor=[0, 0, 0])
    d["materials"][0]["pbrMetallicRoughness"].update(
        metallicRoughnessTexture=dict(index=1), roughnessFactor=1.0
    )
    d["asset"][
        "generator"
    ] = "Atlas teaching surface CC BY-SA 4.0. See FEMALE_PREVIEW.md"
    dump(d, blob, output)
    print("Saved", output, output.stat().st_size, "bytes")
