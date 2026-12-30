import fs from 'node:fs';
import assert from 'node:assert/strict';
import { buildSync } from 'esbuild';
import { createRequire } from 'node:module';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import draco3d from 'draco3d';
import { Mesh, Box3, Vector3 } from 'three';

const api={exports:{}};
const bundle=buildSync({stdin:{contents:[
  'utils/anatomyParser','utils/sexDimorphismFilter','data/clinicalBaseline',
  'data/anatomicalLandmarksCatalog','data/referenceTerms','utils/atlasFinish',
].map(name=>'export * from "./src/'+name+'";').join('\n'),resolveDir:process.cwd()},
  bundle:true,write:false,platform:'node',format:'cjs'});
new Function('module','require','exports',bundle.outputFiles[0].text)(api,createRequire(import.meta.url),api.exports);
const atlas=api.exports;
const io=new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'draco3d.decoder':await draco3d.createDecoderModule(),
});
const glb=async path=>(await io.read('public/models/'+path+'.glb')).getRoot().listNodes();
const buf=fs.readFileSync('public/models/zanatomy/muscular.glb');
const names=new Set(JSON.parse(buf.subarray(20,20+buf.readUInt32LE(12))).nodes.map(n=>n.name));
const cases={
  Adductor_brevis:'7.02.027',Gluteus_minimus_muscle:'7.02.008',Teres_minor_muscle:'6.02.010',
  Rhomboid_minor_muscle:'3.01.008',Coracobrachialis_muscle:'6.02.017',Popliteus_muscle:'7.02.050',
  Fibularis_brevis_muscle:'7.02.042',Vastus_intermedius_muscle:'7.02.022',
  Iliacus_muscle:'7.02.003',Psoas_major:'7.02.004',Psoas_minor:'7.02.005',
};
for(const [k,suffix] of Object.entries(cases))for(const side of ['Left','Right']){
  const name=k+'_'+side;
  if(k!=='Psoas_minor')assert(names.has(name),name);
  const part=atlas.parseAnatomicalString(name);
  const {profile}=atlas.resolveClinicalBaseline(part);
  assert.equal(part.ta98Code,'A04.'+suffix,name);
  assert.equal(profile.ta98Code,part.ta98Code,name);
  assert.equal(profile.laterality,side);
  assert.match(profile.cleanNameAr,/العضلة/);
  assert(profile.origin && profile.insertion && profile.innervation.length>3,name);
}
assert.equal(atlas.resolveClinicalBaseline(atlas.parseAnatomicalString('Adductor_brevis_Left')).profile.cleanNameAr.includes('القصيرة'),true);
assert.equal(atlas.parseAnatomicalString('Unknown_named_muscle').ta98Code,'TA98 Pending');
assert.equal(atlas.isMaleOnlyText('urethra'),false);
for(const name of ['Female urethra','VH_F_Urethra','urethra_female','male urethra','prostatic urethra','Urethra']){
  const m=new Mesh();m.name=name;
  const female=/female|VH_F/i.test(name);
  for(const sex of ['male','female']){
    const expected=female===(sex==='female');
    assert.equal(atlas.isMeshVisibleForSex(m,sex),expected,name);
    assert.equal(atlas.isPartVisibleForSex(atlas.parseAnatomicalString(name),sex),expected,name);
  }
}
const positions=new Map();
let schematic=0;
for(const system of ['visceral','cardiovascular','muscular','nervous']){
  for(const n of await glb('female-integrated/'+system)){
    const data=n.getExtras();
    if(!data.schematic && !data.adaptedFrom) continue;
    const mesh=new Mesh();
    mesh.name=n.getName();
    mesh.userData={...data,system};
    const part=atlas.parseAnatomicalMesh(mesh,system);
    const {profile}=atlas.resolveClinicalBaseline(part);
    const term=atlas.referenceTerm(part.cleanName, part.rawName);
    assert(term && profile.cleanNameAr.includes(term[0]),mesh.name+' '+profile.cleanNameAr);
    assert.equal(profile.system,system,mesh.name);
    assert(atlas.isPartVisibleForSex(part,'female') && !atlas.isPartVisibleForSex(part,'male'),mesh.name);
    if(data.schematic){
      schematic++;
      assert.match(profile.summaryEn,/schematic/,mesh.name);
      assert.match(profile.region,/mammary|areola/i.test(mesh.name)?/Thorax/:/Pelvis|Abdomen/,mesh.name+' '+profile.region);
    }
  }
}
assert.equal(schematic,39);
for(const base of ['Superficial_external_pudendal_artery','Deep_external_pudendal_artery',
  'External_pudendal_veins','Genital_branch_of_genitofemoral_nerve','Ilio-inguinal_nerve','Ilioinguinal_nerve']){
  const name=base+'_Left';
  const mesh=new Mesh();mesh.name=name;
  const bounds={center:new Vector3(.03,.79,.06),radius:.07,maxZ:.07,system:base.includes('nerve')?'nervous':'cardiovascular'};
  const part={...atlas.parseAnatomicalString(name),worldCenter:bounds.center.toArray(),boundingRadius:.07};
  for(const sex of ['male','female']){
    assert(atlas.isMeshVisibleForSex(mesh,sex,bounds),sex+' '+name);
    assert(atlas.isPartVisibleForSex(part,sex),sex+' '+name);
  }
}
for(const system of ['visceral','cardiovascular']){
  const nodes=(await glb('female-integrated/'+system)).filter(n=>!n.getExtras().schematic && !/mammary|areola|nipple|lactiferous|breast/i.test(n.getName()));
  assert.equal(nodes.length,system==='visceral'?58:4);
  for(const n of nodes){
    const name=n.getName();
    const term=atlas.referenceTerm(name);
    assert(term,name);
    const mesh=new Mesh();mesh.name=name;mesh.userData={...n.getExtras(),system};
    const part=atlas.parseAnatomicalMesh(mesh,system);
    const {profile}=atlas.resolveClinicalBaseline(part);
    assert.equal(profile.system,system,name);
    assert.match(profile.region,/Abdomen|Pelvis/i,name);
    assert.doesNotMatch([profile.summaryEn,profile.textbookRefCitation,profile.clinicalNotesEn].join(' '),/sphenoid|Head and Neck/i,name);
    assert.equal(profile.ta98Code,term[2]??'TA98 Pending',name);
    assert(profile.cleanNameAr.includes(term[0]),name+' '+profile.cleanNameAr);
    assert(atlas.isPartVisibleForSex(part,'female'),name);
    assert(!atlas.isPartVisibleForSex(part,'male'),name);
    const a=n.getMesh().listPrimitives()[0].getAttribute('POSITION');
    const b=new Box3(new Vector3(...a.getMin([])),new Vector3(...a.getMax([])));
    const c=b.getCenter(new Vector3());
    assert(!b.isEmpty() && Number.isFinite(c.length()) && a.getCount()>3);
    if(/left/i.test(name))assert(c.x>0,name);
    if(/right/i.test(name))assert(c.x<0,name);
    positions.set(name.slice(5),c);
  }
}
const at=name=>positions.get(name);
assert(at('Body_of_uterus').z<at('Base_of_urinary_bladder').z);
assert(at('Body_of_uterus').z>at('Rectum').z);
assert(at('Vagina').y<at('Cervix').y && at('Cervix').y<at('Body_of_uterus').y);
const lm=atlas.ANATOMICAL_FIDUCIAL_LANDMARKS;
const contacts=lm.filter(f=>f.endpoint!==undefined);
assert.equal(contacts.length,10);
for(const mark of contacts){
  const nodes=await glb('female-integrated/'+mark.system);
  const node=nodes.find(n=>n.getName()==='VH_F_'+mark.parentOrganLabel.replace(/ /g,'_'));
  assert(node?.getExtras().anchors[mark.endpoint].localPoint.length===3, mark.id);
}
assert.notEqual(atlas.atlasFinish('cardiovascular','Ovarian artery'),atlas.atlasFinish('cardiovascular','Ovarian vein'));
assert.notEqual(atlas.atlasFinish('muscular','Biceps muscle'),atlas.atlasFinish('muscular','Biceps tendon'));
assert.equal(new Set(lm.map(x=>x.id)).size,lm.length);
assert.equal(lm.find(x=>x.id==='visc-mcburney-point').system,'integumentary');
assert.deepEqual(lm.filter(x=>x.id.startsWith('visc-ureter-uterine-crossing')).map(x=>x.laterality).sort(),['Left','Right']);
console.log('PASS: 20 bilateral mesh labels, 2 additional psoas minor cases, sex filters, 62 decoded donor nodes, pelvic relationships and '+lm.length+' unique landmark IDs.');
