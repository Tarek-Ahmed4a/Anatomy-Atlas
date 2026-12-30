// Offline geometry inspection in millimetres. Decode normalized accessors before scaling.
import fs from 'node:fs';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import draco3d from 'draco3d';
import { Box3, BufferAttribute, BufferGeometry, Matrix4, Vector3 } from 'three';
import { MeshBVH, ExtendedTriangle } from 'three-mesh-bvh';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

export const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'draco3d.decoder':await draco3d.createDecoderModule(),
  'draco3d.encoder':await draco3d.createEncoderModule(),
});
const frame = JSON.parse(fs.readFileSync('public/models/zanatomy/manifest.json')).sharedWorldTransform;
export const mm = new Matrix4().makeScale(...Array(3).fill(frame.scale*1000))
  .setPosition(...frame.position.map(p=>p*1000));
export const local = mm.clone().invert();
export const all = new Map();
export async function readLayer(file,filter=()=>true) {
  const doc=await io.read('public/models/'+file+'.glb');
  const list=[];
  for(const n of doc.getRoot().listNodes()){
    const name=n.getName();
    if(!n.getMesh() || !filter(name)) continue;
    const mat=mm.clone().multiply(new Matrix4().fromArray(n.getWorldMatrix()));
    const parts=n.getMesh().listPrimitives().map(p=>{
      const a=p.getAttribute('POSITION'),v=new Float32Array(a.getCount()*3),point=[];
      for(let i=0;i<a.getCount();i++) v.set(a.getElement(i,point),i*3);
      return new BufferGeometry().setAttribute('position',new BufferAttribute(v,3))
        .setIndex(new BufferAttribute(p.getIndices().getArray(),1)).applyMatrix4(mat);
    });
    const g=mergeGeometries(parts);
    g.name=name;
    g.userData=n.getExtras();
    g.computeBoundingBox();
    all.set(name,g);
    list.push(g);
  }
  return list;
}
export function tree(g) { return g.boundsTree ??= new MeshBVH(g,{indirect:true}); }
export function nearest(g,p) {
  if(typeof g==='string') g=all.get(g);
  if(!g) throw new Error('Missing anchor at '+JSON.stringify(p));
  return tree(g).closestPointToPoint(new Vector3(...p)).point.toArray();
}
export function intersects(a,b) {
  if(!a.boundingBox)a.computeBoundingBox();
  if(!b.boundingBox)b.computeBoundingBox();
  if(!a.boundingBox.intersectsBox(b.boundingBox))return false;
  if (b.index.count>a.index.count) [a,b]=[b,a];
  const t=new ExtendedTriangle(),box=new Box3(),bvh=tree(a);
  const callbacks={intersectsBounds:bb=>box.intersectsBox(bb),intersectsTriangle:u=>box.intersectsTriangle(u)&&t.intersectsTriangle(u)};
  const pos=b.attributes.position,idx=b.index;
  for(let i=0;i<idx.count;i+=3){
    t.setFromAttributeAndIndices(pos,idx.getX(i),idx.getX(i+1),idx.getX(i+2));
    t.needsUpdate=true;
    box.makeEmpty().expandByPoint(t.a).expandByPoint(t.b).expandByPoint(t.c);
    if(a.boundingBox.intersectsBox(box)&&bvh.shapecast(callbacks))return true;
  }
  return false;
}
