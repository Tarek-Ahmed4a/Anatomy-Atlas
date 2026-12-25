// Input: public/models/ from slorksmo/Human-Atlas, commit
// 5bb5713aab18d7fe9380c3339eb09f173491ea06. Geometry attribution in FEMALE_REFERENCE.md.
// Run manually with node scripts/packFemaleReference.mjs /path/to/public/models
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import { Document, NodeIO } from '@gltf-transform/core';
import { KHRDracoMeshCompression } from '@gltf-transform/extensions';
import { draco } from '@gltf-transform/functions';
import draco3d from 'draco3d';

const input = process.argv[2];
const legs = process.argv[3] === '--legs';
const out = legs ? 'public/models/vhf' : 'public/models/hra-female';
const source = JSON.parse(
  fs.readFileSync(path.join(input, 'atlas-female.json'))
);
assert.equal(source.version, 'Human Reference Atlas female v1.10');
const palette = {
  skeletal: ['skeletal', 'ead6b0'],
  connective: ['skeletal', 'adcbcb'],
  nervous: ['nervous', 'edc069'],
  sensory: ['nervous', '7ab5ba'],
  brain: ['nervous', 'd7a59d'],
  arterial: ['cardiovascular', 'd94f4a'],
  venous: ['cardiovascular', '4675ad'],
  cardiac: ['cardiovascular', 'ac4d50'],
  digestive: ['visceral', 'c9826a'],
  respiratory: ['visceral', 'db9694'],
  lymphatic: ['visceral', '79ae91'],
  urinary: ['visceral', 'd79b6a'],
  reproductive: ['visceral', 'd5767c'],
  muscular: ['muscular', 'bd5550'],
  integumentary: ['integumentary', 'be8b72'],
};
function style(p) {
  const n = p.name.toLowerCase();
  if (p.system === 'donor-muscle') {
    const group = /gluteus|gemellus|obturator|piriformis/.test(n)
      ? 'a7464b'
      : /adductor|gracilis|pectineus/.test(n)
        ? 'c95e55'
        : /tibialis|extensor|peroneus/.test(n)
          ? 'd97a66'
          : /vastus|rectus femoris/.test(n)
            ? 'cf514b'
            : /soleus|gastrocnemius|popliteus|plantaris/.test(n)
              ? 'ac4145'
              : 'bb544d';
    return ['muscular', group];
  }
  const [layer, base] = palette[p.system];
  let color = base;
  if (/ligament|mesovarium|mesosalpinx|pouch/.test(n)) color = 'dfc4ae';
  else if (/ovary|fimbriae|fat \(/.test(n)) color = 'f0bd84';
  else if (/tube|fallopian|vagina/.test(n)) color = 'ba626d';
  else if (/nipple|areola|kidney capsule|liver/.test(n)) color = '995451';
  else if (/ducts|sinuses/.test(n)) color = 'f7dcac';
  else if (/mammary lobes/.test(n)) color = 'd58281';
  else if (/bladder|ureter/.test(n)) color = 'e6b477';
  else if (/rectum/.test(n)) color = 'b37661';
  else if (/spongy/.test(n)) color = 'c89d7a';
  else if (/aorta/.test(n)) color = 'd94f4a';
  return [layer, color];
}
const io = new NodeIO()
  .registerExtensions([KHRDracoMeshCompression])
  .registerDependencies({
    'draco3d.encoder': await draco3d.createEncoderModule(),
    'draco3d.decoder': await draco3d.createDecoderModule(),
  });
const data = new Map();
const parts = source.parts.filter((p) =>
  legs
    ? /^VHF\d{4}$/.test(p.id) && p.system === 'donor-muscle'
    : /^HRAF\d{4}$/.test(p.id) && p.system !== 'pregnancy'
);
assert.equal(parts.length, legs ? 76 : 956);
assert.equal(new Set(parts.map((p) => p.id)).size, legs ? 76 : 956);
fs.mkdirSync(out, { recursive: true });
const manifest = [];
for (const system of new Set(parts.map((p) => style(p)[0]))) {
  const doc = new Document(),
    scene = doc.createScene(system),
    buffer = doc.createBuffer(),
    mats = new Map();
  const group = parts.filter((p) => style(p)[0] === system);
  let faces = 0,
    vertices = 0;
  for (const p of group) {
    if (!data.has(p.chunk)) {
      const src = source.chunks[p.chunk];
      const b = fs.readFileSync(path.join(input, path.basename(src.url)));
      assert.equal(b.length, src.bytes);
      data.set(p.chunk, b);
    }
    const b = data.get(p.chunk);
    const pos = new Float32Array(
      b.buffer,
      b.byteOffset + p.positions,
      p.vertexCount * 3
    );
    const nor = Float32Array.from(
      new Int16Array(b.buffer, b.byteOffset + p.normals, p.vertexCount * 3),
      (v) => v / 32767
    );
    const idx = new Uint32Array(
      b.buffer,
      b.byteOffset + p.indices,
      p.indexCount
    );
    assert(idx.every((i) => i < p.vertexCount) && idx.length % 3 === 0);
    assert(
      pos.every(
        (v, i) =>
          v >= p.bounds[0][i % 3] - 0.00001 && v <= p.bounds[1][i % 3] + 0.00001
      )
    );
    assert(nor.every(Number.isFinite));
    const [, color] = style(p);
    const key = p.system + '-' + color;
    if (!mats.has(key)) {
      const rgb = color
        .match(/../g)
        .map((x) => ((parseInt(x, 16) / 255 + 0.055) / 1.055) ** 2.4);
      mats.set(
        key,
        doc
          .createMaterial(key)
          .setBaseColorFactor([...rgb, 1])
          .setMetallicFactor(0)
          .setRoughnessFactor(0.54)
      );
    }
    const attr = (a, t) =>
      doc.createAccessor().setType(t).setArray(a).setBuffer(buffer);
    const prim = doc
      .createPrimitive()
      .setAttribute('POSITION', attr(pos, 'VEC3'))
      .setAttribute('NORMAL', attr(nor, 'VEC3'))
      .setIndices(attr(idx, 'SCALAR'))
      .setMaterial(mats.get(key));
    const coords = prim.getAttribute('POSITION');
    p.packedBounds = [coords.getMin([]), coords.getMax([])];
    scene.addChild(
      doc
        .createNode(p.id)
        .setExtras({
          hraId: p.id,
          hraLabel: legs
            ? p.name
                .replace(
                  /^Biceps femoris long( head)? /,
                  'Long head of biceps femoris '
                )
                .replace(
                  /^Biceps femoris short( head)? /,
                  'Short head of biceps femoris '
                )
                .replace(
                  /^Gastrocnemius lateral /,
                  'Lateral head of gastrocnemius '
                )
                .replace(
                  /^Gastrocnemius medial /,
                  'Medial head of gastrocnemius '
                )
                .replace(/^Peroneus longus /, 'Fibularis longus ')
                .replace(
                  / \((left|right)\)$/,
                  (_, side) => ' ' + (side === 'left' ? 'Left' : 'Right')
                )
            : p.name,
          hraSystem: p.system,
          hraConcept: p.conceptId,
          organGroupId: p.id,
          system,
        })
        .setMesh(doc.createMesh(p.id).addPrimitive(prim))
    );
    faces += idx.length / 3;
    vertices += p.vertexCount;
  }
  await doc.transform(
    draco({
      quantizePosition: 16,
      quantizeNormal: 11,
      encodeSpeed: 5,
      decodeSpeed: 5,
    })
  );
  const fileName = system + '.glb',
    file = path.join(out, fileName);
  await io.write(file, doc);
  const decoded = await io.read(file);
  assert.equal(decoded.getRoot().listNodes().length, group.length);
  for (const node of decoded.getRoot().listNodes()) {
    const src = group.find((p) => p.id === node.getName());
    const prim = node.getMesh().listPrimitives()[0];
    assert.equal(prim.getIndices().getCount(), src.indexCount);
    const attr = prim.getAttribute('POSITION');
    for (const [i, v] of [attr.getMin([]), attr.getMax([])].entries())
      assert(v.every((n, k) => Math.abs(n - src.packedBounds[i][k]) < 0.0001));
  }
  manifest.push({
    system,
    fileName,
    faceCount: faces,
    vertexCount: vertices,
    meshCount: group.length,
    sizeBytes: fs.statSync(file).size,
  });
  console.log(manifest.at(-1));
}
fs.writeFileSync(
  legs ? 'src/data/legAssets.json' : 'src/data/femaleAssets.json',
  JSON.stringify(manifest, null, 2) + '\n'
);
