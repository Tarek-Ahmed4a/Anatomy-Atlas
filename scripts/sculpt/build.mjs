// Offline sculpt pass only. The viewer consumes ordinary, independently selectable GLBs.
import {BufferAttribute,BufferGeometry} from 'three';
import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {tmpdir} from 'node:os';
import {execFileSync} from 'node:child_process';
import {readLayer,all} from '../atlasGeometry.mjs';

export async function writeGroup(dir,key,parts){
  const list=[], chunks=[];
  for(const g of parts){
    const p=g.attributes.position;
    list.push([g.name,p.count,g.index.count]);
    chunks.push(Buffer.from(p.array.buffer,p.array.byteOffset,p.array.byteLength),
      Buffer.from(Uint32Array.from(g.index.array).buffer));
  }
  await fs.writeFile(path.join(dir,key+'.bin'),Buffer.concat(chunks));
  await fs.writeFile(path.join(dir,key+'.json'),JSON.stringify(list));
}
export async function importGroup(dir,key,layer){
  const file=path.join(dir,key);
  const list=JSON.parse(await fs.readFile(file+'.json','utf8'));
  const data=await fs.readFile(file+'.bin');
  const normals=key==='ni'?await fs.readFile(path.join(dir,'norm.bin')):null;
  let off=0,noff=0;
  for(const [name,n,k] of list){
    let g=layer.find(mesh=>mesh.name===name);
    if(!g){
      if(!/Retromammary_connective_tissue|Linea_alba/.test(name)) throw Error(name);
      g=new BufferGeometry();
      g.name=name;
      g.userData={organGroupId:name,previewFemale:true,schematic:true};
      layer.push(g);
      all.set(name,g);
    }
    const positions=new Float32Array(data.buffer,data.byteOffset+off,n*3);
    off+=n*12;
    g.setAttribute('position',new BufferAttribute(positions,3));
    g.setIndex(new BufferAttribute(new Uint32Array(data.buffer,data.byteOffset+off,k),1));
    off+=4*k;
    if(normals){
      g.setAttribute('normal',new BufferAttribute(new Float32Array(normals.buffer,normals.byteOffset+noff,n*3),3));
      noff+=n*12;
    }
    if(/adipose/.test(name)){
      delete g.userData.hraId;
      g.userData.reconstructed=true;
    }
    g.computeBoundingBox();
    g.boundsTree=null;
  }
  if(off!==data.length || (normals && noff!==normals.length)) throw Error('Geometry size mismatch '+key);
}

export async function sculpt(layers){
  const dir=await fs.mkdtemp(path.join(tmpdir(),'atlas-'));
  const src=fileURLToPath(new URL('.',import.meta.url));
  try{
    layers.integumentary=await readLayer('female-preview/integumentary');
    await writeGroup(dir,'i',layers.integumentary);
    await writeGroup(dir,'v',layers.visceral);
    await writeGroup(dir,'m',await readLayer('zanatomy/muscular',n=>/pectoralis_major|abdominal_oblique|rectus_abdominis|serratus_ant|intercostal|transversus_abdominis/i.test(n)));
    await writeGroup(dir,'b',await readLayer('zanatomy/skeletal',n=>/rib|sternum|costal_cartilage/i.test(n)));
    const run=(cmd,...args)=>execFileSync(cmd,args,{cwd:dir,stdio:'inherit'});
    run('g++','-O3','-shared','-fPIC',path.join(src,'proj.cpp'),'-o','proj.so');
    for(const script of ['model.py','skin.py'])run('python3','-B',path.join(src,script));
    await importGroup(dir,'nv',layers.visceral);
    await importGroup(dir,'nm',layers.muscular);
    await importGroup(dir,'ni',layers.integumentary);
  } finally {
    await fs.rm(dir,{recursive:true,force:true});
  }
}
