// Run from repo root. Source files remain unmodified. All modelling is in mm.
import fs from 'node:fs/promises';
import {refineSurface} from './sculpt/surface.mjs';
import {sculpt} from './sculpt/build.mjs';
import {Document} from '@gltf-transform/core';
import {draco} from '@gltf-transform/functions';
import {LatheGeometry, Vector2, Vector3, Color, TubeGeometry, CatmullRomCurve3, MathUtils} from 'three';
import {io,all,readLayer,nearest,local} from './atlasGeometry.mjs';

const target='public/models/female-integrated/';
await fs.mkdir(target,{recursive:true});
const layers={muscular:[],nervous:[]};
for(const key of ['skeletal','visceral','cardiovascular']){
  layers[key]=await readLayer('female-preview/'+key);
}
const sourceMuscles=await readLayer('zanatomy/muscular',n=>/^(Pubococcygeus_muscle|Pubo-analis_muscle|Iliococcygeus_muscle|Tendinous_arch_of_levator_ani)_/.test(n));
await readLayer('zanatomy/cardiovascular',n=>/internal_iliac|thoracic|Abdominal_aorta|renal_vein|vena_cava/i.test(n));
await readLayer('zanatomy/visceral',n=>/axillary_nodes|iliac_nodes|lumbar_nodes/.test(n));
await readLayer('zanatomy/nervous',n=>/Pudendal_nerve|Intercostal_nerves/.test(n));

function warp(g,fn) {
  const a=g.attributes.position;
  for(let i=0;i<a.count;i++) a.setXYZ(i,...fn(a.getX(i),a.getY(i),a.getZ(i)));
  g.computeBoundingBox();
  g.boundsTree=null;
}
const ramp=(x,a,b)=>MathUtils.smoothstep(x,a,b);
// Match the symphyseal end to the shared symphysis, preserving the lateral acetabulum.
for(const g of layers.skeletal) if(/Pubis|Ischium|Ilium/.test(g.name)) {
  warp(g,(x,y,z)=>[x,y,z+20*(1-ramp(Math.abs(x),20,62))*ramp(z,-20,1)]);
}
for(const g of layers.visceral) {
  if(/bladder/.test(g.name)) warp(g,(x,y,z)=>[x,y,z-.49*Math.max(0,z-15)*(1-ramp(y,876,894))]);
  if(/_ureter$/.test(g.name)){
    const left=g.name.includes('Left'),top=g.boundingBox.max.y;
    warp(g,(x,y,z)=>{
      const t=ramp(y,top-21,top);
      return [x+t*(left?1.5:-.7)+(left?14*ramp(y,1018,1080)*(1-ramp(y,1110,1139)):0),y+t*1.6,z-t*(left?1.3:.5)];
    });
  }
}
function add(layer,name,g,extra={}) {
  g.name='VH_F_'+name;
  g.userData={...extra,previewFemale:true,organGroupId:g.name};
  g.computeBoundingBox();
  all.set(g.name,g);
  layers[layer].push(g);
  return g;
}
for(const g of sourceMuscles){
  const side=g.name.endsWith('Left')?1:-1;
  warp(g,(x,y,z)=>{
    const offset=Math.max(0,22-side*(x+3))*ramp(z,-28,-13)*(1-ramp(z,6,24));
    return [x+side*offset,y,z];
  });
  add('muscular',g.name,g,{adaptedFrom:g.name});
}
// Refit soft tissue before computing the vessel and nerve anchor points.
await sculpt(layers);
const anchor=(name,seed)=>({name,point:nearest(name,seed)});
function route(layer,name,radius,...steps) {
  const points=steps.map(s=>new Vector3(...(s.point??s)));
  const path=new CatmullRomCurve3(points,false,'centripetal');
  const g=new TubeGeometry(path,Math.max(24,Math.ceil(path.getLength()*.65)),radius,12,false);
  if(name==='Puborectalis_muscle'){
    // Narrow the sling to its tendinous attachments.
    const a=g.attributes.position;
    for(let i=0;i<a.count;i++){
      const t=Math.floor(i/13)/g.parameters.tubularSegments;
      const v=new Vector3().fromBufferAttribute(a,i).lerp(path.getPointAt(t),.91*(1-ramp(Math.min(t,1-t),0,.07)));
      a.setXYZ(i,...v.toArray());
    }
  }
  // Finish the two cut faces. Leave the selected parts independent.
  const idx=Array.from(g.index.array),end=g.attributes.position.count-13;
  for(let i=1;i<11;i++) idx.push(0,i+1,i,end,end+i,end+i+1);
  g.setIndex(idx);
  const anchors=steps.filter(s=>s.point).map(({name,point})=>({
    name,point,localPoint:new Vector3(...nearest(g,point)).applyMatrix4(local).toArray(),
  }));
  return add(layer,name,g,{schematic:true,anchors});
}
const neck=anchor('VH_F_Smooth_muscle_of_bladder_neck',[-3.5,862,8]);
route('visceral','Female_urethra',2.6,neck,[-3,853,8],[-3,843,8],[-3,826,6]);
// A hollow band surrounds the urethra without occluding its lumen.
const sleeve=new LatheGeometry([[2.61,842],[4,842],[4.8,845],[4.8,850],[4,853],[2.61,853],[2.61,842]]
  .map(([r,y])=>new Vector2(r,y)),32).translate(-3,0,8);
add('muscular','External_urethral_sphincter',sleeve,{schematic:true});
route('visceral','Anal_canal',6.6,anchor('VH_F_Rectum',[3,872,-48]),[2,862,-55],[0,847,-57],[0,830,-54]);
route('muscular','Puborectalis_muscle',3.1,
  anchor('VH_F_Pubis_compact_bone_left',[19,863,14]),[21,859,-10],[15,858,-48],[2,858,-65],
  [-13,858,-49],[-25,859,-10],anchor('VH_F_Pubis_compact_bone_right',[-23,863,14]));

for(const [side,s] of [['Left',1],['Right',-1]]){
  const lower=side.toLowerCase(),left=s>0;
  const p=(x,y,z)=>[s*x,y,z];
  const z=(name,...seed)=>anchor(name+'_'+side,p(...seed));
  const f=(name,...seed)=>anchor('VH_F_'+side+'_'+name,p(...seed));
  const breast=(x,y,d)=>anchor('VH_F_Mammary_lobes_'+lower,p(x,y,d));
  const blood=(name,r,...steps)=>route('cardiovascular',side+'_'+name,r,...steps);
  const lymph=(name,...steps)=>route('visceral',side+'_'+name,.69,...steps);
  const nerve=(name,...steps)=>route('nervous',side+'_'+name,.6,...steps);
  blood('uterine_artery_proximal_segment',1.22,
    z('Anterior_division_of_internal_iliac_artery',34,957,-15),
    p(37,943,-12),p(41,925,-7),f('uterine_artery',left?44.7:50.3,910,-8));
  blood('uterine_vein_proximal_segment',1.55,
    z('Internal_iliac_vein',26,971,-14),p(31,954,-19),p(36,940,-22),
    f('uterine_vein',left?35.7:50.2,left?929:923,left?-21:-12));
  blood('ovarian_artery',.98,anchor('Abdominal_aorta',[6+s*8,1115,20]),
    p(23,1077,28),p(34,1035,33),p(41,994,28),p(left?44:52,957,25),f('ovary',left?44:51,939,25));
  blood('ovarian_vein',1.45,left?anchor('Left_renal_vein',[23,1134,25]):
    anchor('Inferior_vena_cava_(abdominal_part)',[-18,1118,22]),
    p(29,1079,29),p(39,1036,33),p(46,995,29),p(left?47:55,956,26),f('ovary',left?47:54,937,25));
  lymph('cervical_lymphatic_pathway',anchor('VH_F_Cervix',p(9,900,-4)),p(23,910,4),
    p(30,922,11),z('Medial_external_iliac_nodes',28,943,17));
  lymph('ovarian_lymphatic_pathway',f('ovary',left?43:50,939,22),p(43,976,23),
    p(37,1022,30),p(20,1061,27),anchor('Intermediate_lumbar_nodes',p(2,1100,20)));
  nerve('pudendal_branch_to_urethral_sphincter',z('Pudendal_nerve',11,850,9),p(9,845,6),
    anchor('VH_F_External_urethral_sphincter',[s*4-3,846,8]));
  blood('medial_mammary_arterial_branch',.92,z('Internal_thoracic_artery',15,1370,76),p(22,1316,81),
    p(27,1316,89),p(31,1313.8,101),p(35,1314,114),p(48,1310,134),breast(70,1290,160));
  blood('medial_mammary_venous_branch',1.12,z('Internal_thoracic_veins',15,left?1386:1339,76),...(left?[]:[p(22,1316,81)]),
    p(25,1314,90),p(28,1314.9,101),p(32,1312,114),p(49,1305,135),breast(70,1284,160));
  blood('lateral_mammary_arterial_branch',1.03,z('Lateral_thoracic_artery',126,1295,63),
    p(136,1292,95),p(122,1290,127),breast(111,1290,146));
  blood('lateral_mammary_venous_branch',1.25,z('Lateral_thoracic_vein',126,1290,65),
    p(134,1285,96),p(120,1283,129),breast(110,1282,147));
  lymph('axillary_mammary_lymphatic_pathway',breast(106,1302,144),p(119,1318,111),
    p(131,1335,76),z('Anterior_axillary_nodes',121,1342,40));
  nerve('intercostal_branch_to_areola',z('Intercostal_nerves',95,1310,40),
    p(130,1285,106),p(111,1275,150),anchor('VH_F_Areola_'+lower,p(94,1264,185)));
}
// Preserve the proximal shared vessels and inguinal course. Draw the distal
// segments towards the anterior external tissues in the female reference frame.
// There is no individually segmented labial target. Do not claim an endpoint.
for(const [layer,pattern] of [
  ['cardiovascular',/^(Superficial_external_pudendal_artery|External_pudendal_veins)_(Left|Right)$/],
  ['nervous',/^Genital_branch_of_genitofemoral_nerve_(Left|Right)$/],
]){
  for(const g of await readLayer('zanatomy/'+layer,n=>pattern.test(n))){
    const nerve=layer==='nervous';
    warp(g,(x,y,z)=>{
      const artery=/artery/i.test(g.name), u=Math.abs(x);
      const t=1-ramp(y,755,852);
      const arch=ramp(y,808,857)*(1-ramp(y,882,950));
      // Separate the courses over the pubis. Blend back into the unchanged
      // proximal branch before its junction with the parent vessel or nerve.
      const blend=nerve?1:1-ramp(u,artery?30:26,artery?52:34);
      const reach=nerve?68:artery?75:83;
      const front=reach-17*(1-arch);
      const dz=front-(nerve?52:55)-9*t;
      const midline=(!nerve && !artery) ? (g.name.endsWith("Left")?1:-1)*1.65*(1-ramp(u,1,12)) : 0;
      return [x*(1-.32*t)+midline,y+(nerve?40:51)*t,z+dz*blend*(1-ramp(y,920,960))];
    });
    add(layer,g.name,g,{adaptedFrom:g.name,schematic:true});
  }
}
for(const [layer,parts] of Object.entries(layers)){
  const doc=new Document(),buf=doc.createBuffer(),scene=doc.createScene();
  doc.getRoot().setDefaultScene(scene);
  const colors=new Map();
  if(!['muscular','nervous'].includes(layer)){
    const src=await io.read('public/models/female-preview/'+layer+'.glb');
    for(const n of src.getRoot().listNodes()) if(n.getMesh()) colors.set(n.getName(),n.getMesh().listPrimitives()[0].getMaterial()?.getBaseColorFactor());
  }
  const attr=(a,type)=>doc.createAccessor().setBuffer(buf).setType(type).setArray(a);
  const materials=new Map();
  for(const g of parts){
    const name=g.name;
    const color=/Linea_alba|Retromammary/.test(name)?'e4c4a4':/arter/i.test(name)?'ce4244':/vein|venous/i.test(name)?'456ca8':/lymphatic/.test(name)?'4fae89':
      layer==='nervous'?'f2cc65':layer==='muscular'?'bd6154':'d88b80';
    const rgba=(layer!=='cardiovascular'&&colors.get(name))||[...new Color('#'+color).toArray(),1];
    const key=rgba.join(',');
    if(!materials.has(key)) materials.set(key,doc.createMaterial().setBaseColorFactor(rgba).setMetallicFactor(0).setRoughnessFactor(.64));
    g.applyMatrix4(local);
    if(!g.attributes.normal) g.computeVertexNormals();
    const prim=doc.createPrimitive().setAttribute('POSITION',attr(g.attributes.position.array,'VEC3'))
      .setAttribute('NORMAL',attr(g.attributes.normal.array,'VEC3')).setIndices(attr(g.index.array,'SCALAR')).setMaterial(materials.get(key));
    scene.addChild(doc.createNode(name).setExtras({...g.userData,previewFemale:true}).setMesh(doc.createMesh(name).addPrimitive(prim)));
  }
  await doc.transform(draco({quantizePosition:16,quantizeNormal:11,quantizationVolume:'scene'}));
  await io.write(target+layer+'.glb',doc);
  console.log(layer,parts.length);
}
await refineSurface();
