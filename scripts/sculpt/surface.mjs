// Run once on the newly encoded Preview 5 intermediate. The decoded geometry
// is also the reference used by the fit tests, in the common atlas frame.
import {writeGroup,importGroup} from './build.mjs';
import {io,local,readLayer} from '../atlasGeometry.mjs';
import fs from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {execFileSync} from 'node:child_process';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {Document} from '@gltf-transform/core';
import {draco} from '@gltf-transform/functions';

export async function refineSurface(){
  const name='female-integrated/integumentary';
  const skin=await readLayer(name);
  const dir=await fs.mkdtemp(path.join(tmpdir(),'surface-'));
  const src=fileURLToPath(new URL('.',import.meta.url));
  const run=(cmd,...args)=>execFileSync(cmd,args,{cwd:dir,stdio:'inherit'});
  try{
    await writeGroup(dir,'i',skin);
    const marks=await readLayer('female-integrated/visceral',n=>/^VH_F_Areola_(left|right)$/i.test(n));
    if(marks.length!==2) throw Error('Expected two paired surface references');
    await writeGroup(dir,'marks',marks);
    run('g++','-O3','-shared','-fPIC',path.join(src,'proj.cpp'),'-o','proj.so');
    run('python3','-B',path.join(src,'refine.py'));
    await importGroup(dir,'ni',skin);
    const tint=await fs.readFile(path.join(dir,'tint.bin'));
    const doc=new Document(),buf=doc.createBuffer(),scene=doc.createScene();
    doc.getRoot().setDefaultScene(scene);
    const mat=doc.createMaterial().setMetallicFactor(0).setRoughnessFactor(.71);
    const attr=(a,type='VEC3')=>doc.createAccessor().setBuffer(buf).setType(type).setArray(a);
    let offset=0;
    for(const g of skin){
      g.applyMatrix4(local);
      const {position,normal}=g.attributes;
      const rgb=new Uint8Array(tint.buffer,tint.byteOffset+offset,position.count*3);
      offset+=rgb.length;
      const prim=doc.createPrimitive().setAttribute('POSITION',attr(position.array))
        .setAttribute('NORMAL',attr(normal.array))
        .setAttribute('COLOR_0',attr(rgb).setNormalized(true))
        .setIndices(attr(g.index.array,'SCALAR')).setMaterial(mat);
      scene.addChild(doc.createNode(g.name).setExtras({...g.userData,previewFemale:true})
        .setMesh(doc.createMesh(g.name).addPrimitive(prim)));
    }
    if(offset!==tint.length) throw Error('Invalid surface tint length');
    await doc.transform(draco({quantizePosition:16,quantizeNormal:11,quantizationVolume:'scene'}));
    await io.write('public/models/'+name+'.glb',doc);
  }finally{
    await fs.rm(dir,{recursive:true,force:true});
  }
}
