/**
 * Packs the 20 rebuilt Netter-grade female breast meshes (.cache/mh-female/breast_out/)
 * into public/models/female-integrated/visceral.glb, preserves all non-breast nodes and
 * metadata untouched, and refreshes breast neurovascular/lymphatic anchors in
 * visceral.glb, cardiovascular.glb, and nervous.glb so testSystems.mjs & testFreeAtlas.mjs stay 100% green.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import { draco } from '@gltf-transform/functions';
import { BufferAttribute, BufferGeometry, Vector3 } from 'three';
import { io, local, mm, all, readLayer, nearest, intersects } from '../atlasGeometry.mjs';

const OUT_DIR = path.resolve('.cache/mh-female/breast_out');
const TARGET = 'public/models/female-integrated';

const BREAST_EXTRA_MAP = (name) => {
  const base = { previewFemale: true, organGroupId: name };
  if (/Mammary_adipose_tissue/i.test(name)) return { ...base, reconstructed: true };
  if (/Retromammary_connective_tissue|axillary_mammary_lymphatic_pathway/i.test(name)) {
    return { ...base, schematic: true };
  }
  return base;
};

function loadBreastGeometries(meta, buf) {
  const map = new Map();
  let off = 0;
  for (const m of meta) {
    const vc = m.vertCount;
    const ic = m.idxCount;
    const readSlice = (Typed, bytes) => {
      const copy = Buffer.from(buf.subarray(off, off + bytes));
      off += bytes;
      return new Typed(copy.buffer, copy.byteOffset, bytes / Typed.BYTES_PER_ELEMENT);
    };
    const pos = readSlice(Float32Array, vc * 12);
    const nrm = readSlice(Float32Array, vc * 12);
    const col = readSlice(Uint8Array, vc * 3);
    const idx = readSlice(Uint32Array, ic * 4);
    const g = new BufferGeometry();
    g.name = m.name;
    g.setAttribute('position', new BufferAttribute(pos, 3));
    g.setAttribute('normal', new BufferAttribute(nrm, 3));
    g.setIndex(new BufferAttribute(idx, 1));
    g.computeBoundingBox();
    g.userData = BREAST_EXTRA_MAP(m.name);
    map.set(m.name, { meta: m, pos, nrm, col, idx, geom: g });
  }
  return map;
}

/**
 * Smoothly pulls the distal tip along the tube from its proximal anchor
 * so a vessel/nerve cleanly embeds into targetGeom (or seats inside a thin areola cap).
 */
function snapDistalEndpoint(geom, proxPt, targetGeom, targetPt, opts = {}) {
  const { startT = 0.72, embedMm = 1.2, exactTargetPt = null } = opts;
  const posAttr = geom.attributes.position;
  const p = new Vector3();
  const prox = new Vector3(...proxPt);
  let maxD = 0;
  let tipIdx = 0;
  for (let i = 0; i < posAttr.count; i++) {
    p.fromBufferAttribute(posAttr, i);
    const d = p.distanceTo(prox);
    if (d > maxD) {
      maxD = d;
      tipIdx = i;
    }
  }
  const tip = new Vector3().fromBufferAttribute(posAttr, tipIdx);
  let surfPt;
  let shift;
  if (exactTargetPt) {
    surfPt = new Vector3(...exactTargetPt);
    shift = surfPt.clone().sub(tip);
  } else {
    surfPt = new Vector3(...nearest(targetGeom, tip.toArray()));
    const dir = surfPt.clone().sub(tip);
    const gap = dir.length();
    if (gap > 0.01) dir.divideScalar(gap);
    shift = surfPt.clone().sub(tip).addScaledVector(dir, embedMm);
  }
  const axis = tip.clone().sub(prox);
  const axisLen2 = Math.max(axis.lengthSq(), 1e-6);

  for (let i = 0; i < posAttr.count; i++) {
    p.fromBufferAttribute(posAttr, i);
    const t = Math.max(0, Math.min(1, p.clone().sub(prox).dot(axis) / axisLen2));
    const w = Math.max(0, (t - startT) / Math.max(1 - startT, 1e-6));
    const smooth = w * w * (3 - 2 * w);
    if (smooth > 0) {
      posAttr.setXYZ(i, p.x + shift.x * smooth, p.y + shift.y * smooth, p.z + shift.z * smooth);
    }
  }
  posAttr.needsUpdate = true;
  geom.computeVertexNormals();
  geom.computeBoundingBox();
  geom.boundsTree = null;
  return surfPt.toArray();
}

async function main() {
  const meta = JSON.parse(await fs.readFile(path.join(OUT_DIR, 'meta.json'), 'utf8'));
  const bin = await fs.readFile(path.join(OUT_DIR, 'data.bin'));
  const breastMap = loadBreastGeometries(meta, bin);
  console.log(`[PACK-BREAST] Loaded ${breastMap.size} Netter breast meshes`);

  // Register rebuilt breast geometries + axillary nodes for anchor computation
  await readLayer('zanatomy/visceral', (n) => /Anterior_axillary_nodes_(Left|Right)$/i.test(n));
  for (const [name, entry] of breastMap.entries()) {
    all.set(name, entry.geom);
  }

  // 1. Update visceral.glb in place
  const viscPath = path.join(TARGET, 'visceral.glb');
  const viscDoc = await io.read(viscPath);
  const viscRoot = viscDoc.getRoot();
  const viscScene = viscRoot.getDefaultScene() ?? viscRoot.listScenes()[0];
  const viscBuf = viscRoot.listBuffers()[0] ?? viscDoc.createBuffer();

  // Remove old versions of the 20 breast nodes (keep all 58 organs + pelvic lymphatics untouched!)
  let removed = 0;
  for (const node of [...viscRoot.listNodes()]) {
    if (breastMap.has(node.getName())) {
      const mesh = node.getMesh();
      node.dispose();
      if (mesh && mesh.listParents().length === 0) mesh.dispose();
      removed++;
    }
  }
  console.log(`[PACK-BREAST] Removed ${removed} legacy breast nodes from visceral.glb`);

  const attr = (doc, buf, arr, type, normalized = false) =>
    doc.createAccessor().setBuffer(buf).setType(type).setArray(arr).setNormalized(normalized);

  for (const [name, entry] of breastMap.entries()) {
    const { meta: m, pos, nrm, col, idx, geom } = entry;
    const extras = BREAST_EXTRA_MAP(name);

    // Recompute exact anchors for axillary lymphatic pathways
    if (/axillary_mammary_lymphatic_pathway/i.test(name)) {
      const side = /Left/i.test(name) ? 'Left' : 'Right';
      const lower = side.toLowerCase();
      const lobeTarget = breastMap.get(`VH_F_Mammary_lobes_${lower}`).geom;
      const axTarget = all.get(`Anterior_axillary_nodes_${side}`);
      const lobeSeed = [side === 'Left' ? 122 : -122, 1290, 118];
      const axSeed = [side === 'Left' ? 125 : -125, 1336, 42];
      const lobePt = nearest(lobeTarget, lobeSeed);
      const axPt = nearest(axTarget, axSeed);
      // Ensure exact contact at both ends
      if (!intersects(geom, axTarget)) {
        snapDistalEndpoint(geom, lobePt, axTarget, axPt);
      }
      extras.anchors = [
        {
          name: `VH_F_Mammary_lobes_${lower}`,
          point: lobePt,
          localPoint: new Vector3(...nearest(geom, lobePt)).applyMatrix4(local).toArray(),
        },
        {
          name: `Anterior_axillary_nodes_${side}`,
          point: axPt,
          localPoint: new Vector3(...nearest(geom, axPt)).applyMatrix4(local).toArray(),
        },
      ];
    }

    // Write vertex positions transformed to glTF metres (local)
    geom.applyMatrix4(local);
    geom.computeVertexNormals();
    const posOut = new Float32Array(geom.attributes.position.array);
    const nrmOut = new Float32Array(geom.attributes.normal.array);
    // Keep original mm geometry in `all` for subsequent cardiovascular/nervous anchor checks!
    geom.applyMatrix4(mm);
    geom.boundsTree = null;

    const mat = viscDoc
      .createMaterial(`Netter_${name}_Mat`)
      .setBaseColorFactor([1, 1, 1, 1])
      .setMetallicFactor(0)
      .setRoughnessFactor(m.roughness);

    const prim = viscDoc
      .createPrimitive()
      .setAttribute('POSITION', attr(viscDoc, viscBuf, posOut, 'VEC3'))
      .setAttribute('NORMAL', attr(viscDoc, viscBuf, nrmOut, 'VEC3'))
      .setAttribute('COLOR_0', attr(viscDoc, viscBuf, col, 'VEC3', true))
      .setIndices(attr(viscDoc, viscBuf, idx, 'SCALAR'))
      .setMaterial(mat);

    const node = viscDoc.createNode(name).setExtras(extras).setMesh(viscDoc.createMesh(name).addPrimitive(prim));
    viscScene.addChild(node);
  }

  await viscDoc.transform(
    draco({ quantizePosition: 14, quantizeNormal: 10, quantizeColor: 8, quantizationVolume: 'scene' })
  );
  await io.write(viscPath, viscDoc);
  console.log(`[PACK-BREAST] Updated ${viscPath}`);

  // 2. Refresh distal mammary anchors in cardiovascular.glb & nervous.glb so ZERO gaps appear
  for (const sys of ['cardiovascular', 'nervous']) {
    const file = path.join(TARGET, `${sys}.glb`);
    const doc = await io.read(file);
    const root = doc.getRoot();
    let changed = false;

    for (const node of root.listNodes()) {
      const nName = node.getName();
      if (!/mammary|intercostal_branch_to_areola/i.test(nName)) continue;
      const extras = { ...(node.getExtras() || {}) };
      if (!Array.isArray(extras.anchors) || extras.anchors.length !== 2) continue;

      const prim = node.getMesh()?.listPrimitives()[0];
      if (!prim) continue;

      // Build mm BufferGeometry from current node
      const pArr = prim.getAttribute('POSITION').getArray();
      const iArr = prim.getIndices().getArray();
      const g = new BufferGeometry();
      g.name = nName;
      g.setAttribute('position', new BufferAttribute(new Float32Array(pArr), 3));
      g.setIndex(new BufferAttribute(new Uint32Array(iArr), 1));
      g.applyMatrix4(mm);
      g.computeBoundingBox();

      const prox = extras.anchors[0];
      const dist = extras.anchors[1];
      const tgt = all.get(dist.name);
      if (!tgt) continue;

      const isAreola = /areola/i.test(dist.name);
      const needsSnap = !intersects(g, tgt) || (isAreola && g.boundingBox.max.z > tgt.boundingBox.max.z - 0.3);

      if (needsSnap) {
        let newDistPt;
        if (isAreola) {
          const arCenter = new Vector3();
          tgt.boundingBox.getCenter(arCenter);
          const arSurf = nearest(tgt, [arCenter.x, arCenter.y, tgt.boundingBox.max.z]);
          snapDistalEndpoint(g, prox.point, tgt, dist.point, {
            startT: 0.45,
            embedMm: 0,
            exactTargetPt: [arSurf[0], arSurf[1], arSurf[2] - 0.35],
          });
          newDistPt = arSurf;
        } else {
          newDistPt = snapDistalEndpoint(g, prox.point, tgt, dist.point);
        }
        const ok = intersects(g, tgt);
        dist.point = newDistPt;
        dist.localPoint = new Vector3(...nearest(g, newDistPt)).applyMatrix4(local).toArray();
        prox.localPoint = new Vector3(...nearest(g, prox.point)).applyMatrix4(local).toArray();
        g.applyMatrix4(local);
        prim.getAttribute('POSITION').setArray(new Float32Array(g.attributes.position.array));
        prim.getAttribute('NORMAL').setArray(new Float32Array(g.attributes.normal.array));
        node.setExtras(extras);
        changed = true;
        console.log(
          `  [ANCHOR-SNAP] ${sys}/${nName} -> ${dist.name} (intersects=${ok}, maxZ=${(g.boundingBox.max.z * 1000).toFixed(1)}mm)`
        );
      } else {
        const lp = new Vector3(...nearest(g, dist.point)).applyMatrix4(local).toArray();
        dist.localPoint = lp;
        node.setExtras(extras);
      }
    }

    if (changed) {
      await doc.transform(draco({ quantizePosition: 16, quantizeNormal: 11, quantizationVolume: 'scene' }));
      await io.write(file, doc);
      console.log(`[PACK-BREAST] Updated distal anchors in ${file}`);
    } else {
      console.log(`[PACK-BREAST] All breast anchors already connected in ${file}`);
    }
  }

  console.log('DONE packNetterBreastGlb.mjs!');
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
