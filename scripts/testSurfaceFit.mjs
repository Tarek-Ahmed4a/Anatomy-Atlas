// Regression check for the offline female skin fit in atlas millimetres.
// Sample triangle centroids across every skin region. Distances are unsigned.
// Run testSurface.mjs separately for the full triangle intersection test.
import assert from 'node:assert/strict';
import { Vector3 } from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { readLayer, tree } from './atlasGeometry.mjs';

const skin = await readLayer('female-integrated/integumentary');
const body = [];
for (const system of ['skeletal','muscular','nervous','cardiovascular','visceral','integumentary']) {
  const overlay = system === 'integumentary' ? [] : await readLayer('female-integrated/' + system);
  const replaced = new Set(overlay.map(g => g.userData.adaptedFrom).filter(Boolean));
  const shared = await readLayer('zanatomy/' + system, name => {
    if (system === 'integumentary') return /fascia|intermuscular_septum|palmar_aponeurosis/i.test(name);
    return !replaced.has(name) && !/penis|testic|testis|epididymis|ductus_deferens|^urethra$|prostate|scrot|spermatic|seminal/i.test(name);
  });
  body.push(...overlay, ...shared);
}
const index = tree(mergeGeometries(body));
const center = new Vector3(), vertex = new Vector3(), gaps = [];
for (const g of skin) {
  const pos = g.attributes.position;
  for (let i = 0; i < g.index.count; i += 3 * 17) {
    center.set(0,0,0);
    for (let j = 0; j < 3; j++) center.add(vertex.fromBufferAttribute(pos, g.index.getX(i+j)));
    gaps.push(index.closestPointToPoint(center.divideScalar(3)).distance);
  }
}
gaps.sort((a,b) => a-b);
const median = gaps[Math.floor(gaps.length/2)];
const within = gaps.filter(d => Math.abs(d-3) <= 1).length / gaps.length;
console.log({regions: skin.length, samples: gaps.length, medianMm: median, fractionWithinOneMm: within});
assert.equal(skin.length, 248);
assert(Math.abs(median-3) < 0.25, 'Unexpected median skin gap');
assert(within >= 0.75, 'Check the skin fit and model scale');
