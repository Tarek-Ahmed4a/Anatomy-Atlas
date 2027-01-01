// Regression limits for this triangulation only. Compare surface shading across
// adjacent vertices, independent of camera, lights and vertex colors. These are
// visual tolerances in degrees. Recalibrate if mesh density changes.
import {io} from './atlasGeometry.mjs';
import assert from 'node:assert/strict';
const file=process.argv[2] || 'public/models/female-integrated/integumentary.glb';
const doc=await io.read(file);
const groups=[
  ['abdomen',/^(Umbilical|Epigastric|Hypochondriac)_region_/i,5.5],
  ['back',/^(Lumbar|Scapular|Infrascapular)_region_/i,3.7],
  ['knees',/^(Anterior|Posterior)_region_of_knee_/i,5],
  ['upper arms',/^(Anterior|Posterior)_region_of_arm_/i,19],
  ['thighs',/^(Anterior|Posterior)_region_of_thigh_/i,9]
];
for (const [region,match,maxDegrees] of groups) {
  const angles=[];
  for (const node of doc.getRoot().listNodes()) {
    if (!match.test(node.getName())) continue;
    for (const part of node.getMesh().listPrimitives()) {
      const normal=part.getAttribute('NORMAL'), ids=part.getIndices().getArray();
      const a=[],b=[];
      for (let i=0;i<ids.length;i++) {
        normal.getElement(ids[i],a);
        normal.getElement(ids[i%3===2 ? i-2 : i+1],b);
        const dot=a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
        angles.push(Math.acos(Math.max(-1,Math.min(1,dot)))*180/Math.PI);
      }
    }
  }
  angles.sort((a,b)=>a-b);
  const p95=angles[Math.floor(angles.length*.95)];
  console.log(region, {edgeSamples: angles.length, p95Degrees: p95});
  assert(angles.length > 0 && p95 <= maxDegrees, region + ' shading changed beyond the contour tolerance');
}
