// Surface distances at the same model-space samples before and after registration.
// These regression limits compare atlas meshes. They are not clinical reference values.
import assert from 'node:assert/strict';
import {Ray,Vector3,DoubleSide} from 'three';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import {readLayer,tree,intersects} from './atlasGeometry.mjs';
const before=await readLayer('female-preview/visceral');
const after=await readLayer('female-integrated/visceral');
const muscles=await readLayer('zanatomy/muscular',n=>/pectoralis_major|abdominal_oblique|rectus_abdominis|transversus_abdominis/i.test(n));
const wall=mergeGeometries(muscles);
const skin=mergeGeometries(await readLayer('female-integrated/integumentary'));
function depth(g,x,y,front){
  const ray=new Ray(new Vector3(x,y,front?300:0),new Vector3(0,0,front?-1:1));
  return tree(g).raycastFirst(ray,DoubleSide)?.point.z;
}
for(const [side,s] of [['left',1],['right',-1]]){
  const tissue=list=>list.find(g=>g.name==='VH_F_Mammary_adipose_tissue_'+side);
  const pad=after.find(g=>g.name==='VH_F_Retromammary_connective_tissue_'+side);
  const old=[],current=[],cover=[],residual=[];
  for(let x=40;x<=120;x+=4)for(let y=1240;y<=1340;y+=4){
    const z=depth(wall,s*x,y,true);
    if(!z) continue;
    const a=depth(tissue(before),s*x,y,false),b=depth(tissue(after),s*x,y,false);
    if(!a||!b)continue;
    old.push(a-z);current.push(b-z);
    cover.push(depth(skin,s*x,y,true)-depth(tissue(after),s*x,y,true));
    const back=depth(pad,s*x,y,false);
    if(back)residual.push(back-z);
  }
  const med=a=>a.sort((a,b)=>a-b)[Math.floor(a.length/2)];
  console.log(side,old.length,'samples. Median depth gap (mm)',med(old).toFixed(2),'->',med(current).toFixed(2),'with connective tissue',med(residual).toFixed(2),'min skin margin',Math.min(...cover).toFixed(2));
  assert(old.length>400 && residual.length>old.length*.85);
  assert(med(current)<med(old)*.5 && med(residual)<med(current));
  assert(Math.min(...cover)>0 && Math.min(...current)>0);
  assert(intersects(pad,tissue(after)));
}
const abdomen=muscles.filter(g=>!/pectoralis/i.test(g.name));
for(const list of [before,after]){
  const collisions=list.filter(g=>/ileum|jejunum|colon|cecum|appendix|ileocecal/i.test(g.name)&&abdomen.some(m=>intersects(m,g)));
  console.log('Bowel vs abdominal muscle', collisions.map(g=>g.name));
  if(list===after) assert.equal(collisions.length,0);
}
