// Packs .cache/mh-female/out/ binary buffers + PBR textures into Draco-compressed GLBs:
//   public/models/female-integrated/integumentary.glb
//   public/models/female-integrated/portrait_details.glb
import fs from 'node:fs/promises';
import path from 'node:path';
import { Document } from '@gltf-transform/core';
import { draco } from '@gltf-transform/functions';
import { io, local } from '../atlasGeometry.mjs';
import { BufferAttribute, BufferGeometry } from 'three';

const OUT = path.resolve('.cache/mh-female/out');
const TEX = path.join(OUT, 'textures');

async function buildIntegumentary() {
  console.log('[PACK] Building public/models/female-integrated/integumentary.glb ...');
  const meta = JSON.parse(await fs.readFile(path.join(OUT, 'skin_meta.json'), 'utf8'));
  const data = await fs.readFile(path.join(OUT, 'skin_data.bin'));
  const albedo = await fs.readFile(path.join(TEX, 'skin_albedo.jpg'));
  const normal = await fs.readFile(path.join(TEX, 'skin_normal.png'));
  const mr = await fs.readFile(path.join(TEX, 'skin_mr.png'));

  const doc = new Document();
  const buf = doc.createBuffer();
  const scene = doc.createScene();
  doc.getRoot().setDefaultScene(scene);

  const texBase = doc.createTexture('Female_Skin_Albedo')
    .setMimeType('image/jpeg')
    .setImage(new Uint8Array(albedo));
  const texNrm = doc.createTexture('Female_Skin_Normal')
    .setMimeType('image/png')
    .setImage(new Uint8Array(normal));
  const texMr = doc.createTexture('Female_Skin_MR')
    .setMimeType('image/png')
    .setImage(new Uint8Array(mr));

  const mat = doc.createMaterial('Female_Skin_PBR')
    .setBaseColorFactor([1, 1, 1, 1])
    .setBaseColorTexture(texBase)
    .setNormalTexture(texNrm)
    .setNormalScale(0.75)
    .setMetallicRoughnessTexture(texMr)
    .setMetallicFactor(0.0)
    .setRoughnessFactor(1.0);

  const attr = (arr, type = 'VEC3', norm = false) =>
    doc.createAccessor().setBuffer(buf).setType(type).setArray(arr).setNormalized(norm);

  let off = 0;
  for (const m of meta) {
    const vc = m.vertCount;
    const ic = m.idxCount;
    const pos = new Float32Array(data.buffer.slice(data.byteOffset + off, data.byteOffset + off + vc * 12)); off += vc * 12;
    const nrm = new Float32Array(data.buffer.slice(data.byteOffset + off, data.byteOffset + off + vc * 12)); off += vc * 12;
    const uv = new Float32Array(data.buffer.slice(data.byteOffset + off, data.byteOffset + off + vc * 8)); off += vc * 8;
    const col = new Uint8Array(data.buffer.slice(data.byteOffset + off, data.byteOffset + off + vc * 3)); off += vc * 3;
    const idx = new Uint32Array(data.buffer.slice(data.byteOffset + off, data.byteOffset + off + ic * 4)); off += ic * 4;

    const g = new BufferGeometry();
    g.setAttribute('position', new BufferAttribute(new Float32Array(pos), 3));
    g.setAttribute('normal', new BufferAttribute(new Float32Array(nrm), 3));
    g.applyMatrix4(local);

    const prim = doc.createPrimitive()
      .setAttribute('POSITION', attr(g.attributes.position.array, 'VEC3'))
      .setAttribute('NORMAL', attr(g.attributes.normal.array, 'VEC3'))
      .setAttribute('TEXCOORD_0', attr(new Float32Array(uv), 'VEC2'))
      .setAttribute('COLOR_0', attr(new Uint8Array(col), 'VEC3', true))
      .setIndices(attr(new Uint32Array(idx), 'SCALAR'))
      .setMaterial(mat);

    scene.addChild(
      doc.createNode(m.name)
        .setExtras({ organGroupId: m.name, previewFemale: true })
        .setMesh(doc.createMesh(m.name).addPrimitive(prim))
    );
  }
  if (off !== data.length) throw new Error(`skin_data.bin size mismatch: ${off} != ${data.length}`);

  await doc.transform(
    draco({
      quantizePosition: 16,
      quantizeNormal: 11,
      quantizeTexcoord: 14,
      quantizationVolume: 'scene',
    })
  );
  const dst = 'public/models/female-integrated/integumentary.glb';
  await io.write(dst, doc);
  const st = await fs.stat(dst);
  console.log(`  Wrote ${dst} (${(st.size / 1024 / 1024).toFixed(2)} MB, ${meta.length} nodes)`);
}

async function buildPortraitDetails() {
  console.log('[PACK] Building public/models/female-integrated/portrait_details.glb ...');
  const meta = JSON.parse(await fs.readFile(path.join(OUT, 'portrait_meta.json'), 'utf8'));
  const data = await fs.readFile(path.join(OUT, 'portrait_data.bin'));
  const eyeTex = await fs.readFile(path.join(TEX, 'eye_albedo.jpg'));
  const hairTex = await fs.readFile(path.join(TEX, 'hair_albedo.png'));
  const hairNrm = await fs.readFile(path.join(TEX, 'hair_normal.png'));

  const doc = new Document();
  const buf = doc.createBuffer();
  const scene = doc.createScene();
  doc.getRoot().setDefaultScene(scene);

  const mats = {
    Female_Eye_PBR: doc.createMaterial('Female_Eye_PBR')
      .setBaseColorTexture(doc.createTexture('Eye_Albedo').setMimeType('image/jpeg').setImage(new Uint8Array(eyeTex)))
      .setMetallicFactor(0.0)
      .setRoughnessFactor(0.14),
    Female_Eyebrows_PBR: doc.createMaterial('Female_Eyebrows_PBR')
      .setBaseColorFactor([0.16, 0.09, 0.06, 1.0])
      .setMetallicFactor(0.0)
      .setRoughnessFactor(0.65)
      .setDoubleSided(true),
    Female_Eyelashes_PBR: doc.createMaterial('Female_Eyelashes_PBR')
      .setBaseColorFactor([0.07, 0.04, 0.03, 1.0])
      .setMetallicFactor(0.0)
      .setRoughnessFactor(0.60)
      .setDoubleSided(true),
    Female_Hair_PBR: doc.createMaterial('Female_Hair_PBR')
      .setBaseColorTexture(doc.createTexture('Hair_Albedo').setMimeType('image/png').setImage(new Uint8Array(hairTex)))
      .setNormalTexture(doc.createTexture('Hair_Normal').setMimeType('image/png').setImage(new Uint8Array(hairNrm)))
      .setNormalScale(0.75)
      .setMetallicFactor(0.0)
      .setRoughnessFactor(0.54)
      .setAlphaMode('MASK')
      .setAlphaCutoff(0.50)
      .setDoubleSided(true),
  };

  const attr = (arr, type = 'VEC3') =>
    doc.createAccessor().setBuffer(buf).setType(type).setArray(arr);

  let off = 0;
  for (const m of meta) {
    const vc = m.vertCount;
    const ic = m.idxCount;
    const pos = new Float32Array(data.buffer, data.byteOffset + off, vc * 3); off += vc * 12;
    const nrm = new Float32Array(data.buffer, data.byteOffset + off, vc * 3); off += vc * 12;
    let uv = null;
    if (m.hasUV) {
      uv = new Float32Array(data.buffer, data.byteOffset + off, vc * 2); off += vc * 8;
    }
    const idx = new Uint32Array(data.buffer, data.byteOffset + off, ic); off += ic * 4;

    const g = new BufferGeometry();
    g.setAttribute('position', new BufferAttribute(new Float32Array(pos), 3));
    g.setAttribute('normal', new BufferAttribute(new Float32Array(nrm), 3));
    g.applyMatrix4(local);

    const prim = doc.createPrimitive()
      .setAttribute('POSITION', attr(g.attributes.position.array, 'VEC3'))
      .setAttribute('NORMAL', attr(g.attributes.normal.array, 'VEC3'))
      .setIndices(attr(new Uint32Array(idx), 'SCALAR'))
      .setMaterial(mats[m.material]);
    if (uv) prim.setAttribute('TEXCOORD_0', attr(new Float32Array(uv), 'VEC2'));

    scene.addChild(
      doc.createNode(m.name)
        .setExtras({ previewFemale: true, cosmeticPortrait: true })
        .setMesh(doc.createMesh(m.name).addPrimitive(prim))
    );
  }
  if (off !== data.length) throw new Error(`portrait_data.bin size mismatch: ${off} != ${data.length}`);

  await doc.transform(
    draco({
      quantizePosition: 16,
      quantizeNormal: 11,
      quantizeTexcoord: 12,
      quantizationVolume: 'scene',
    })
  );
  const dst = 'public/models/female-integrated/portrait_details.glb';
  await io.write(dst, doc);
  const st = await fs.stat(dst);
  console.log(`  Wrote ${dst} (${(st.size / 1024 / 1024).toFixed(2)} MB, ${meta.length} nodes)`);
}

await buildIntegumentary();
await buildPortraitDetails();
console.log('DONE packFemaleSkinGlb.mjs!');
