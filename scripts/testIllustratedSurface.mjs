// Inspect the deployed GLB after Draco decoding, including the selection mask.
import assert from 'node:assert/strict';
import {io} from './atlasGeometry.mjs';
const doc = await io.read('public/models/female-integrated/integumentary.glb');
const regions = new Set();
for (const node of doc.getRoot().listNodes()) {
  if (!node.getMesh()) continue;
  const name = node.getName();
  assert.equal(node.getExtras().organGroupId, name);
  assert(node.getExtras().previewFemale);
  regions.add(name);
  for (const part of node.getMesh().listPrimitives()) {
    const mat = part.getMaterial();
    assert(mat.getEmissiveTexture()?.getImage()?.length, name);
    assert(mat.getMetallicRoughnessTexture()?.getImage()?.length, name);
    const uv = part.getAttribute('TEXCOORD_0'), pos = part.getAttribute('POSITION');
    assert.equal(uv.getCount(), pos.getCount(), name);
    let low=1, high=0, eye=0;
    const pair=[], xyz=[];
    for (let i=0;i<uv.getCount();i++) {
      const [weight,roughness] = uv.getElement(i,pair);
      assert(weight>=-0.001 && weight<=1.001 && roughness>0.2 && roughness<=1, name);
      low=Math.min(low,weight);
      high=Math.max(high,weight);
      if (roughness<0.53) {
        const [x,y,z]=pos.getElement(i,xyz);
        assert(Math.abs(Math.abs(x)-3.1)<1.5 && Math.abs(y-159.1)<0.65 && z>6.0, name);
        eye++;
      }
    }
    assert(low<.01, name + ' edge mask');
    if (/^(Umbilical_region|Gluteal_region)_/.test(name)) assert(high>.98, name);
    if (/^Orbital_region_/.test(name)) assert(eye>30, name);
  }
}
assert.equal(regions.size,248);
console.log('Verified regional IDs, highlight masks and roughness coordinates on',regions.size,'regions');
