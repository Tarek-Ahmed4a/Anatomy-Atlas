// Pull only the selected female structures, registering them in Z-Anatomy coordinates.
// Source and usage in FREE_PREVIEW.md. All coordinates share the same donor frame.
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';

import { NodeIO } from '@gltf-transform/core';
import { KHRDracoMeshCompression } from '@gltf-transform/extensions';
import { draco, prune } from '@gltf-transform/functions';
import draco3d from 'draco3d';
import { Vector3, Matrix3, Matrix4, Quaternion, Euler, MathUtils } from 'three';

const io = new NodeIO().registerExtensions([KHRDracoMeshCompression]).registerDependencies({
  'draco3d.decoder':await draco3d.createDecoderModule(),
  'draco3d.encoder':await draco3d.createEncoderModule(),
});
const target = JSON.parse(fs.readFileSync('public/models/zanatomy/manifest.json')).sharedWorldTransform;
const offset = new Vector3(...target.position);
// Approximate fit to the existing skeleton. Coordinates are in metres.
const transform = new Matrix4().compose(
  new Vector3(.005,.2142812076,-.0061811685),
  new Quaternion().setFromEuler(new Euler(.12,0,0)), new Vector3(.83,.85,.77));
const normalMatrix = new Matrix3().getNormalMatrix(transform);
const directory = process.argv[2];
assert(directory, 'Pass the source hra-female directory');
const out = 'public/models/hra-pelvis';
fs.mkdirSync(out, {recursive:true});
const overrides = {
  409:'Isthmus of uterine tube Right',414:'Isthmus of uterine tube Left',
  417:'Round ligament of uterus Left',418:'Round ligament of uterus Right',
  437:'Uterine horns',514:'Terminal ileum',523:'Cecum',
  609:'Dome of urinary bladder',610:'Smooth muscle of bladder neck',
  611:'Base of urinary bladder',
};
for (const [system, hash, include] of [
  ['visceral','00aa7e64911d79baaad1c9c78b3a7c1d5b7d350b',i=>
    (i>=406 && i<=443 && i!==416) || (i>=512 && i<=526 && i!==515 && i!==516)
      || i===592 || (i>=608 && i<=614)],
  ['cardiovascular','c869afde6b7569392815c5ddf52bc04f4cbccebf',i=> i>=629 && i<=632],
]){
  const b=fs.readFileSync(path.join(directory,system+'.glb'));
  assert.equal(createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),hash);
  const doc=await io.readBinary(b);
  doc.getRoot().getAsset().copyright='HRA, K. Browne & H. Schlehlein, CC BY 4.0. See FREE_PREVIEW.md';
  for(const n of doc.getRoot().listNodes()){
    const i=Number(n.getName().slice(4));
    if(!include(i)){n.dispose();continue}
    const m=n.getMesh(),p=m.listPrimitives()[0];
    const label=overrides[i]??n.getExtras().hraLabel.replace(/[()]/g,'');
    n.setName('VH_F_'+label.replace(/ /g,'_'));
    m.setName(n.getName());
    const pos=p.getAttribute('POSITION'),nor=p.getAttribute('NORMAL');
    const v=new Vector3(), normal=new Vector3();
    // Blend only the upper ureters to the two original renal pelvis endpoints.
    const shift=i===592?new Vector3(.005,.032,-.029):i===608?new Vector3(-.023,.057,-.039):null;
    for(let k=0;k<pos.getCount();k++){
      v.fromArray(pos.getElement(k,[])).applyMatrix4(transform);
      normal.fromArray(nor.getElement(k,[])).applyNormalMatrix(normalMatrix);
      if(shift){
        const t=MathUtils.clamp((v.y-.94)/.14,0,1);
        v.addScaledVector(shift,t*t*(3-2*t));
        const derivative=6*t*(1-t)/.14;
        normal.y-=derivative*normal.dot(shift)/(1+derivative*shift.y);
        normal.normalize();
      }
      pos.setElement(k,v.sub(offset).divideScalar(target.scale).toArray());
      nor.setElement(k,normal.toArray());
    }
  }
  await doc.transform(prune(),draco({quantizePosition:16,quantizeNormal:11}));
  const dest=path.join(out,system+'.glb');
  await io.write(dest,doc);
  const verified=await io.read(dest);
  assert.equal(verified.getRoot().listNodes().length,system==='visceral'?58:4);
}
