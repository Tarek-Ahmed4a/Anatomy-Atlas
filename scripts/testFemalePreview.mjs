import assert from 'node:assert/strict';
import {NodeIO} from '@gltf-transform/core';
import {ALL_EXTENSIONS} from '@gltf-transform/extensions';
import draco3d from 'draco3d';
import {Box3,BufferAttribute, BufferGeometry, Matrix4} from 'three';
import {MeshBVH,ExtendedTriangle} from 'three-mesh-bvh';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';

const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'draco3d.decoder': await draco3d.createDecoderModule(),
});
async function read(file, match = () => true) {
  const doc = await io.read('public/models/' + file + '.glb');
  return doc.getRoot().listNodes().filter(n => n.getMesh() && match(n.getName())).map(n => {
    const parts = n.getMesh().listPrimitives().map(p => {
      // Z-Anatomy includes normalized Int16 positions. Bake into float before transforms.
      const accessor = p.getAttribute('POSITION');
      const positions = new Float32Array(accessor.getCount()*3);
      const point = [];
      for (let i=0; i<accessor.getCount(); i++) positions.set(accessor.getElement(i,point),i*3);
      assert(positions.every(Number.isFinite));
      return new BufferGeometry().setAttribute('position', new BufferAttribute(positions,3))
        .setIndex(new BufferAttribute(p.getIndices().getArray(),1))
        .applyMatrix4(new Matrix4().fromArray(n.getWorldMatrix()));
    });
    const geometry = mergeGeometries(parts);
    geometry.name = n.getName();
    geometry.computeBoundingBox();
    return geometry;
  });
}
const skin = await read('female-integrated/integumentary');
const pelvis = await read('female-integrated/skeletal');
const organs = await read('female-integrated/visceral');
const vessels = await read('female-integrated/cardiovascular');
const chest = organs.filter(g=>!g.name.includes('lymphatic') && /mammary|areola|nipple|lactiferous|breast/i.test(g.name));
const pec = await read('zanatomy/muscular', n => /pectoralis_major/i.test(n));
assert.equal(chest.length,18);
assert.equal(pelvis.length,14);
assert.equal(organs.length,84);
assert.equal(vessels.length,24);
assert.equal(vessels.filter(g=>/external_pudendal/i.test(g.name)).length,4);
assert(pec.length >= 6);
assert(skin.length > 100);
for (const g of [...pelvis,...chest,...vessels]) {
  if (/left/i.test(g.name)) assert(g.boundingBox.min.x+g.boundingBox.max.x>0,g.name);
  if (/right/i.test(g.name)) assert(g.boundingBox.min.x+g.boundingBox.max.x<0,g.name);
}
function intersections(parts, others) {
  const merged=mergeGeometries(parts);
  const tree = new MeshBVH(merged);
  const box = new Box3();
  const triangle = new ExtendedTriangle();
  const callbacks = {
    intersectsBounds: b => b.intersectsBox(box),
    intersectsTriangle: t => box.intersectsTriangle(t) && t.intersectsTriangle(triangle),
  };
  return others.filter(g => {
    const positions = g.attributes.position;
    for (let i=0; i<g.index.count; i+=3) {
      triangle.setFromAttributeAndIndices(positions,
        g.index.getX(i), g.index.getX(i+1), g.index.getX(i+2));
      triangle.needsUpdate = true;
      box.makeEmpty().expandByPoint(triangle.a).expandByPoint(triangle.b).expandByPoint(triangle.c);
      if (tree.shapecast(callbacks)) return true;
    }
    return false;
  }).map(g=>g.name);
}
console.log('Testing decoded female meshes');
const hits = {
  muscle: intersections(pec,chest),
  surface: intersections(skin,[...pec,...chest,...organs.filter(g=>/uterus|vagina|rectum|bladder|cervix/i.test(g.name)),...pelvis]),
};
console.log('Preview intersections', hits);
assert.deepEqual(hits,{muscle:[],surface:[]});
console.log('PASS: decoded skin regions',skin.length,'pelvis',pelvis.length,'breast',chest.length,'pectoralis major nodes',pec.length);
