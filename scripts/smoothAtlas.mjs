// Rebuild the studio GLBs from a pristine public/models/zanatomy directory.
// Only averages authored normals at coincident corners within one primitive.
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { draco } from '@gltf-transform/functions';
import draco3d from 'draco3d';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import path from 'node:path';
const root = process.argv[2];
const dest = 'public/models/zanatomy';
const io = new NodeIO()
  .registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({
    'draco3d.encoder': await draco3d.createEncoderModule(),
    'draco3d.decoder': await draco3d.createDecoderModule(),
  });
function smooth(prim) {
  const pos = prim.getAttribute('POSITION'),
    norm = prim.getAttribute('NORMAL');
  const indices = prim.getIndices().getArray(),
    map = new Map(),
    groups = [];
  const p = [],
    q = [],
    r = [],
    n = [];
  for (let i = 0; i < pos.getCount(); i++) {
    pos.getElement(i, p);
    const key = p.join(',');
    if (!map.has(key)) map.set(key, [0, 0, 0]);
    groups.push(map.get(key));
  }
  if (map.size === pos.getCount()) return 0;
  for (let j = 0; j < indices.length; j += 3) {
    for (let k = 0; k < 3; k++) {
      const i = indices[j + k];
      pos.getElement(i, p);
      pos.getElement(indices[j + ((k + 1) % 3)], q);
      pos.getElement(indices[j + ((k + 2) % 3)], r);
      norm.getElement(i, n);
      for (let a = 0; a < 3; a++) {
        q[a] -= p[a];
        r[a] -= p[a];
      }
      const dot = q[0] * r[0] + q[1] * r[1] + q[2] * r[2];
      const lengths = Math.hypot(...q) * Math.hypot(...r);
      if (lengths === 0) continue;
      const w = Math.acos(Math.min(1, Math.max(-1, dot / lengths)));
      for (let a = 0; a < 3; a++) groups[i][a] += n[a] * w;
    }
  }
  let count = 0;
  for (const v of map.values()) {
    const len = Math.hypot(...v);
    if (len > 0) for (let a = 0; a < 3; a++) v[a] /= len;
  }
  for (let i = 0; i < groups.length; i++) {
    norm.getElement(i, n);
    const v = groups[i],
      dot = v[0] * n[0] + v[1] * n[1] + v[2] * n[2];
    if (dot > 0.69 && dot < 0.999999) {
      norm.setElement(i, v);
      count++;
    }
  }
  return count;
}
const manifest = JSON.parse(fs.readFileSync(path.join(root, 'manifest.json')));
for (const row of manifest.models) {
  const doc = await io.read(path.join(root, row.file));
  const rootNode = doc.getRoot();
  assert(!rootNode.getExtras().studioNormals, 'Provide original source models');
  const original = [];
  let changes = 0;
  for (const m of rootNode.listMeshes())
    for (const p of m.listPrimitives()) {
      const pos = p.getAttribute('POSITION');
      original.push({
        min: pos.getMinNormalized([]),
        max: pos.getMaxNormalized([]),
        indices: p.getIndices().getCount(),
      });
      changes += smooth(p);
    }
  if (changes) {
    rootNode.setExtras({ ...rootNode.getExtras(), studioNormals: 1 });
    await doc.transform(
      draco({
        quantizePosition: 16,
        quantizeNormal: 11,
        encodeSpeed: 5,
        decodeSpeed: 5,
      })
    );
    const blob = await io.writeBinary(doc);
    const decoded = (await io.readBinary(blob)).getRoot();
    const prims = decoded.listMeshes().flatMap((m) => m.listPrimitives());
    assert.equal(prims.length, original.length);
    assert.deepEqual(
      decoded.listNodes().map((n) => n.getName()),
      rootNode.listNodes().map((n) => n.getName())
    );
    for (const [i, prim] of prims.entries()) {
      assert.equal(prim.getIndices().getCount(), original[i].indices);
      const pos = prim.getAttribute('POSITION');
      for (const [k, v] of [
        ['min', pos.getMinNormalized([])],
        ['max', pos.getMaxNormalized([])],
      ])
        assert(v.every((x, j) => Math.abs(x - original[i][k][j]) < 0.004));
    }
    fs.writeFileSync(path.join(dest, row.file), blob);
    row.meshCount = prims.length;
    row.faceCount = prims.reduce(
      (s, p) => s + p.getIndices().getCount() / 3,
      0
    );
    row.vertexCount = prims.reduce(
      (s, p) => s + p.getAttribute('POSITION').getCount(),
      0
    );
    row.sizeBytes = blob.length;
    row.localPath = '/models/zanatomy/' + row.file + '?v=studio1';
  }
  console.log(row.file, changes, row.sizeBytes);
}
fs.writeFileSync(
  path.join(dest, 'manifest.json'),
  JSON.stringify(manifest, null, 2) + '\n'
);
