// Whole-surface checks on the compressed output, independent of viewer opacity.
// Detect meshes crossing the shell. A disjoint mesh is not proof of containment.
import assert from 'node:assert/strict';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import {io,readLayer,intersects} from './atlasGeometry.mjs';

const skin=await readLayer('female-integrated/integumentary');
const source=await readLayer('female-preview/integumentary');
assert.deepEqual(skin.map(g=>g.name).sort(),source.map(g=>g.name).sort());
assert.equal(skin.length,248);
const doc=await io.read('public/models/female-integrated/integumentary.glb');
for(const mesh of doc.getRoot().listMeshes()){
  for(const p of mesh.listPrimitives()){
    const color=p.getAttribute('COLOR_0');
    assert.equal(color.getCount(),p.getAttribute('POSITION').getCount());
    assert(color.getNormalized() && color.getType()==='VEC3');
    assert(p.getAttribute('NORMAL').getArray().every(Number.isFinite));
  }
}
const shell=mergeGeometries(skin);
let count=0;
const collisions=[];
for(const system of ['skeletal','muscular','nervous','cardiovascular','visceral','integumentary']){
  const overlay=system==='integumentary'?[]:await readLayer('female-integrated/'+system);
  const adapted=new Set(overlay.map(g=>g.userData.adaptedFrom).filter(Boolean));
  const shared=await readLayer('zanatomy/'+system,n=>{
    if(system==='integumentary')return /fascia|intermuscular_septum|palmar_aponeurosis/i.test(n);
    if(adapted.has(n))return false;
    // Exclude male structures and the original long urethra, which has its own overlay.
    return !/penis|testis|epididymis|ductus_deferens|^urethra$/i.test(n);
  });
  for(const g of [...shared,...overlay]){
    count++;
    if(intersects(shell,g))collisions.push(g.name);
  }
}
console.log('Surface crossings in',count,'atlas and overlay meshes',collisions);
assert.deepEqual(collisions,[]);
