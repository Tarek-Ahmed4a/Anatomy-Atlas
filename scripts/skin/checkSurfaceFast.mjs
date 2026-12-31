// Fast exact BVH crossing reporter matching scripts/testSurface.mjs
// Outputs colliding mesh names and approximate offending points to .cache/mh-female/out/collisions.json
import fs from 'node:fs/promises';
import { Box3 } from 'three';
import { ExtendedTriangle } from 'three-mesh-bvh';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { readLayer, tree } from '../atlasGeometry.mjs';

const skin = await readLayer('female-integrated/integumentary');
const shell = mergeGeometries(skin);
const bvh = tree(shell);

const collisions = [];
const points = [];
let count = 0;

for (const system of ['skeletal', 'muscular', 'nervous', 'cardiovascular', 'visceral', 'integumentary']) {
  const overlay = system === 'integumentary' ? [] : await readLayer('female-integrated/' + system);
  const adapted = new Set(overlay.map((g) => g.userData?.adaptedFrom).filter(Boolean));
  const shared = await readLayer('zanatomy/' + system, (n) => {
    if (system === 'integumentary') return /fascia|intermuscular_septum|palmar_aponeurosis/i.test(n);
    if (adapted.has(n)) return false;
    return !/penis|testis|epididymis|ductus_deferens|^urethra$/i.test(n);
  });

  for (const g of [...shared, ...overlay]) {
    count++;
    if (!g.boundingBox) g.computeBoundingBox();
    if (!shell.boundingBox) shell.computeBoundingBox();
    if (!g.boundingBox.intersectsBox(shell.boundingBox)) continue;

    const t = new ExtendedTriangle();
    const box = new Box3();
    const hitPts = [];
    const callbacks = {
      intersectsBounds: (bb) => box.intersectsBox(bb),
      intersectsTriangle: (u) => box.intersectsTriangle(u) && t.intersectsTriangle(u),
    };
    const pos = g.attributes.position;
    const idx = g.index;
    for (let i = 0; i < idx.count; i += 3) {
      t.setFromAttributeAndIndices(pos, idx.getX(i), idx.getX(i + 1), idx.getX(i + 2));
      t.needsUpdate = true;
      box.makeEmpty().expandByPoint(t.a).expandByPoint(t.b).expandByPoint(t.c);
      if (shell.boundingBox.intersectsBox(box) && bvh.shapecast(callbacks)) {
        const cx = (t.a.x + t.b.x + t.c.x) / 3;
        const cy = (t.a.y + t.b.y + t.c.y) / 3;
        const cz = (t.a.z + t.b.z + t.c.z) / 3;
        hitPts.push([+cx.toFixed(2), +cy.toFixed(2), +cz.toFixed(2)]);
        if (hitPts.length >= 120) break;
      }
    }
    if (hitPts.length > 0) {
      collisions.push({ name: g.name, system, hits: hitPts.length, sample: hitPts[0] });
      points.push(...hitPts);
    }
  }
}

await fs.mkdir('.cache/mh-female/out', { recursive: true });
await fs.writeFile('.cache/mh-female/out/collisions.json', JSON.stringify({ count, collisions, points }, null, 2));
console.log(`Checked ${count} meshes. Collisions: ${collisions.length} (${points.length} sampled hit triangles)`);
for (const c of collisions.slice(0, 40)) {
  console.log(`  [${c.system}] ${c.name} (${c.hits} hits) @ [${c.sample.join(', ')}]`);
}
if (collisions.length > 40) console.log(`  ... and ${collisions.length - 40} more`);
