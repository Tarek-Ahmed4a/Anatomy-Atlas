import assert from 'node:assert/strict';
import {Vector3} from 'three';
import {all,mm,readLayer,nearest,intersects} from './atlasGeometry.mjs';
const skin=await readLayer('female-integrated/integumentary');
const bones=await readLayer('zanatomy/skeletal',n=>/rib|sternum|costal_cartilage|clavicle|vertebra/i.test(n));
await readLayer('zanatomy/cardiovascular',n=>/internal_iliac|thoracic|Abdominal_aorta|renal_vein|vena_cava/i.test(n));
await readLayer('zanatomy/visceral',n=>/axillary_nodes|iliac_nodes|lumbar_nodes|Renal_pelvis/.test(n));
await readLayer('zanatomy/nervous',n=>/Pudendal_nerve|Intercostal_nerves/.test(n));
const pelvis=await readLayer('female-integrated/skeletal');
const parts=(await Promise.all(['visceral','muscular','nervous','cardiovascular'].map(l=>readLayer('female-integrated/'+l)))).flat();
const pairs=[];
const hits=(g,others)=>others.filter(b=>intersects(g,b)).map(b=>b.name);
const failed=[];
for(const g of parts){
  const {name,userData}=g;
  if(userData.anchors?.length===2) pairs.push(g);
  for(const {name:other,point,localPoint} of userData.anchors||[]){
    const restored=new Vector3(...localPoint).applyMatrix4(mm);
    assert(restored.distanceTo(new Vector3(...nearest(g,restored.toArray())))<.05,name+' landmark off surface');
    const d=new Vector3(...nearest(g,point)).distanceTo(new Vector3(...point));
    if(!intersects(g,all.get(other))) failed.push([name,'gap',other,d.toFixed(2)]);
  }
  if(userData.schematic||userData.adaptedFrom||/ureter$|bladder/.test(name)){
    // The arch and sling attach to the compact pubis. Still reject penetration into cancellous bone.
    // Source Z-Anatomy Platysma already drapes across Clavicle; only its anterior neck sheet is adapted.
    const conflicts=hits(g,[...skin,...bones,...pelvis]).filter(n=>
      !(/Puborectalis|Tendinous_arch/.test(name) && /Pubis_compact/.test(n)) &&
      !(/Platysma/.test(name) && /Clavicle/.test(n)));
    if(conflicts.length) failed.push([name,'overlap',...conflicts]);
    if(/urethra|sphincter|pubo/i.test(name)&&intersects(g,all.get('VH_F_Vagina'))) failed.push([name,'vagina']);
    if(/uterine|ovarian/.test(name)&&userData.schematic){
      const clashes=hits(g,parts.filter(a=>/_ureter$/.test(a.name)));
      if(clashes.length)failed.push([name,...clashes]);
    }
  }
}
for(const side of ['Left','Right']){
  const ureter=all.get('VH_F_'+side+'_ureter');
  for(const n of ['Renal_pelvis_'+side,'VH_F_Base_of_urinary_bladder']){
    if(!intersects(ureter,all.get(n))) failed.push([side,n,'gap']);
  }
}
assert.equal(pairs.length,27);
assert.equal(pairs.filter(g=>/lymphatic/.test(g.name)).length,6);
assert.equal(pairs.filter(g=>/intercostal|pudendal/.test(g.name)).length,4);
assert.equal(pairs.filter(g=>/arter|venous|vein/.test(g.name)).length,16);
console.log(pairs.length,'two-ended paths',JSON.stringify(failed));
assert.equal(failed.length,0);

// Six fitted courses have a known proximal attachment only. Crossing unrelated
// neighbouring vessels must not be mistaken for a successful attachment.
const sharedVessels=await readLayer('zanatomy/cardiovascular',n=>/^(Great_saphenous_vein|Femoral_artery|Femoral_vein|Deep_external_pudendal_artery)_/.test(n));
const parentNerves=await readLayer('zanatomy/nervous',n=>/^Genitofemoral_nerve_/.test(n));
const branches=parts.filter(g=>/external_pudendal|genitofemoral/i.test(g.name));
assert.equal(branches.length,6);
for(const branch of branches){
  const side=branch.name.split('_').at(-1);
  const parent=/nerve/i.test(branch.name)?'Genitofemoral_nerve':
    /veins/i.test(branch.name)?'Great_saphenous_vein':'Femoral_artery';
  const candidates=[...sharedVessels,...parentNerves,...branches.filter(g=>g!==branch)];
  assert.deepEqual(hits(branch,candidates),[parent+'_'+side],branch.name);
}
console.log('Six proximal neurovascular attachments verified.');
