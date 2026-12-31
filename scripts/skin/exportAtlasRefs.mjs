// Exports Z-Anatomy & Preview 6 reference geometry in shared atlas millimetres
// into .cache/mh-female/refs/ for offline Python/C++ realistic female skin fitting.
import fs from 'node:fs/promises';
import path from 'node:path';
import { BufferGeometry } from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { readLayer } from '../atlasGeometry.mjs';

const OUT_DIR = path.resolve('.cache/mh-female/refs');
await fs.mkdir(OUT_DIR, { recursive: true });

function writePacked(file, parts) {
  const meta = [];
  const chunks = [];
  let offset = 0;
  for (const g of parts) {
    const pos = g.attributes.position.array;
    const idx = Uint32Array.from(g.index.array);
    meta.push({
      name: g.name,
      vertOffset: offset,
      vertCount: pos.length / 3,
      idxCount: idx.length,
    });
    chunks.push(
      Buffer.from(pos.buffer, pos.byteOffset, pos.byteLength),
      Buffer.from(idx.buffer, idx.byteOffset, idx.byteLength)
    );
    offset += pos.length / 3;
  }
  return Promise.all([
    fs.writeFile(path.join(OUT_DIR, file + '.json'), JSON.stringify(meta)),
    fs.writeFile(path.join(OUT_DIR, file + '.bin'), Buffer.concat(chunks)),
  ]);
}

function stats(g) {
  g.computeBoundingBox();
  const bb = g.boundingBox;
  const p = g.attributes.position;
  let sx = 0, sy = 0, sz = 0;
  for (let i = 0; i < p.count; i++) {
    sx += p.getX(i);
    sy += p.getY(i);
    sz += p.getZ(i);
  }
  return {
    name: g.name,
    min: [bb.min.x, bb.min.y, bb.min.z],
    max: [bb.max.x, bb.max.y, bb.max.z],
    centroid: [sx / p.count, sy / p.count, sz / p.count],
  };
}

console.log('Reading reference skin regions (248)...');
const refSkin = await readLayer('female-preview/integumentary');
await writePacked('ref_skin_248', refSkin);

console.log('Reading breast references...');
const breast = await readLayer(
  'female-integrated/visceral',
  (n) => /VH_F_(Areola|Nipple|Mammary_adipose_tissue|Mammary_lobes|Main_lactiferous)/i.test(n)
);
await writePacked('breast', breast);

console.log('Reading all internal collision meshes (matching testSurface.mjs)...');
const internal = [];
for (const system of ['skeletal', 'muscular', 'nervous', 'cardiovascular', 'visceral', 'integumentary']) {
  const overlay = system === 'integumentary' ? [] : await readLayer('female-integrated/' + system);
  const adapted = new Set(overlay.map((g) => g.userData?.adaptedFrom).filter(Boolean));
  const shared = await readLayer('zanatomy/' + system, (n) => {
    if (system === 'integumentary') return /fascia|intermuscular_septum|palmar_aponeurosis/i.test(n);
    if (adapted.has(n)) return false;
    return !/penis|testis|epididymis|ductus_deferens|^urethra$/i.test(n);
  });
  for (const g of [...shared, ...overlay]) internal.push(g);
}
await writePacked('internal_all', internal);

// Extract key skeletal/eye/limb landmarks for accurate posing & registration
const skelMap = new Map();
for (const g of internal) skelMap.set(g.name, g);

const landmarkNames = [
  'Sclera_Left', 'Sclera_Right', 'Cornea_Left', 'Cornea_Right', 'Iris_Left', 'Iris_Right',
  'Mandible', 'Frontal_bone', 'Parietal_bone_Left', 'Parietal_bone_Right', 'Occipital_bone', 'Nasal_bone_Left', 'Nasal_bone_Right',
  'Clavicle_Left', 'Clavicle_Right', 'Humerus_Left', 'Humerus_Right',
  'Radius_Left', 'Radius_Right', 'Ulna_Left', 'Ulna_Right',
  'Femur_Left', 'Femur_Right', 'Patella_Left', 'Patella_Right',
  'Tibia_Left', 'Tibia_Right', 'Fibula_Left', 'Fibula_Right',
  'Talus_Left', 'Talus_Right', 'Calcaneus_Left', 'Calcaneus_Right',
  'VH_F_Areola_left', 'VH_F_Areola_right', 'VH_F_Nipple_left', 'VH_F_Nipple_right',
  'VH_F_Mammary_adipose_tissue_left', 'VH_F_Mammary_adipose_tissue_right',
  'VH_F_Ilium_compact_left', 'VH_F_Ilium_compact_right',
  'VH_F_Pubis_compact_left', 'VH_F_Pubis_compact_right',
  'VH_F_Ischium_compact_left', 'VH_F_Ischium_compact_right',
  'VH_F_Sacrum', 'VH_F_Coccyx',
  'VH_F_Uterus', 'VH_F_Body_of_uterus', 'VH_F_Base_of_urinary_bladder',
];
const landmarks = {};
for (const n of landmarkNames) {
  if (skelMap.has(n)) landmarks[n] = stats(skelMap.get(n));
}

// Compute hand & foot extremal stats per side
for (const side of ['Left', 'Right']) {
  for (let d = 1; d <= 5; d++) {
    const names = [...skelMap.keys()].filter((k) =>
      new RegExp(`Distal_phalanx_of_${d}(?:st|nd|rd|th)_digit_of_hand_${side}$|Distal_phalanx_of_${['thumb','index','middle','ring','little'][d-1]}`, 'i').test(k)
    );
    if (names.length) landmarks[`hand_distal_${d}_${side}`] = stats(skelMap.get(names[0]));
  }
  const foot = [...skelMap.keys()].filter((k) => new RegExp(`phalanx.*foot_${side}$|metatarsal.*_${side}$|calcaneus_${side}$`, 'i').test(k));
  if (foot.length) {
    const merged = mergeGeometries(foot.map((k) => skelMap.get(k)));
    merged.name = `foot_skeleton_${side}`;
    landmarks[`foot_skeleton_${side}`] = stats(merged);
  }
  const hand = [...skelMap.keys()].filter((k) => new RegExp(`phalanx.*hand_${side}$|metacarpal.*_${side}$`, 'i').test(k));
  if (hand.length) {
    const merged = mergeGeometries(hand.map((k) => skelMap.get(k)));
    merged.name = `hand_skeleton_${side}`;
    landmarks[`hand_skeleton_${side}`] = stats(merged);
  }
}

// Save exact key eye & body landmark JSON
await fs.writeFile(path.join(OUT_DIR, 'landmarks.json'), JSON.stringify(landmarks, null, 2));

// Also save Z-Anatomy skin bbox & face/chin/ear reference stats
const zSkin = await readLayer('zanatomy/integumentary', (n) => !/fascia|intermuscular_septum|palmar_aponeurosis|hair|eyelash|pubic/i.test(n));
await writePacked('zanatomy_skin_ref', zSkin);

console.log(`Exported ${refSkin.length} ref skin regions, ${breast.length} breast meshes, ${internal.length} internal collision meshes, ${Object.keys(landmarks).length} landmarks.`);
for (const k of ['Sclera_Left', 'Sclera_Right', 'Cornea_Left', 'Cornea_Right', 'VH_F_Areola_left', 'VH_F_Areola_right', 'VH_F_Nipple_left', 'VH_F_Nipple_right']) {
  if (landmarks[k]) console.log(`  ${k}:`, landmarks[k].centroid.map((v) => +v.toFixed(2)), 'minY:', +landmarks[k].min[1].toFixed(2), 'maxZ:', +landmarks[k].max[2].toFixed(2));
}
