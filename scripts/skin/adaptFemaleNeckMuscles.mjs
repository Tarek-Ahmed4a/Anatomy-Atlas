// Idempotent, cross-platform adaptation of Platysma_Left/Right for the sleek female neck.
// Tucks ONLY the anterior neck sheet posteriorly inside the slender female cervicomental angle
// while staying well anterior to cervical vertebrae and clavicles.
import { draco } from '@gltf-transform/functions';
import { Color, MathUtils } from 'three';
import { io, local, readLayer } from '../atlasGeometry.mjs';

const TARGET = 'public/models/female-integrated/muscular.glb';

async function main() {
  const doc = await io.read(TARGET);
  const root = doc.getRoot();
  const scene = root.getDefaultScene() ?? root.listScenes()[0];
  const buf = root.listBuffers()[0] ?? doc.createBuffer();

  // Remove any previously added VH_F_Platysma_* nodes so this script is 100% idempotent
  for (const node of [...root.listNodes()]) {
    if (/^VH_F_Platysma_(Left|Right)$/i.test(node.getName())) {
      const mesh = node.getMesh();
      node.dispose();
      if (mesh && mesh.listParents().length === 0) mesh.dispose();
    }
  }

  const muscles = await readLayer('zanatomy/muscular', (n) => /^Platysma_(Left|Right)$/.test(n));
  if (muscles.length !== 2) {
    throw new Error(`Expected 2 Platysma muscles, found ${muscles.length}`);
  }

  const mat = doc
    .createMaterial('VH_F_Platysma_Mat')
    .setBaseColorFactor([...new Color('#bd6154').toArray(), 1])
    .setMetallicFactor(0)
    .setRoughnessFactor(0.64);

  for (const g of muscles) {
    const pos = g.attributes.position;
    let maxTuck = 0;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const y = pos.getY(i);
      const z = pos.getZ(i);
      const ty = MathUtils.smoothstep(y, 1442, 1468) * (1 - MathUtils.smoothstep(y, 1528, 1554));
      const tx = 1 - MathUtils.smoothstep(Math.abs(x), 48, 76);
      const tz = MathUtils.smoothstep(z, 16, 34);
      const tuck = 12.5 * ty * tx * tz;
      if (tuck > maxTuck) maxTuck = tuck;
      pos.setXYZ(i, x, y, z - tuck);
    }
    pos.needsUpdate = true;
    g.computeVertexNormals();
    g.applyMatrix4(local);

    const name = 'VH_F_' + g.name;
    const attr = (arr, type) => doc.createAccessor().setBuffer(buf).setType(type).setArray(arr);
    const prim = doc
      .createPrimitive()
      .setAttribute('POSITION', attr(new Float32Array(g.attributes.position.array), 'VEC3'))
      .setAttribute('NORMAL', attr(new Float32Array(g.attributes.normal.array), 'VEC3'))
      .setIndices(attr(new Uint32Array(g.index.array), 'SCALAR'))
      .setMaterial(mat);

    const node = doc
      .createNode(name)
      .setExtras({ adaptedFrom: g.name, previewFemale: true, organGroupId: name })
      .setMesh(doc.createMesh(name).addPrimitive(prim));
    scene.addChild(node);
    console.log(`Adapted ${name}: ${pos.count} verts, maxTuck=${maxTuck.toFixed(2)} mm`);
  }

  await doc.transform(draco({ quantizePosition: 16, quantizeNormal: 11, quantizationVolume: 'scene' }));
  await io.write(TARGET, doc);
  console.log(`Updated ${TARGET}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
