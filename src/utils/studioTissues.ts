import * as THREE from 'three';

// Apply only to the atlas' untextured material library. Preserve incoming scans.
export function finishTissue(mat: THREE.Material) {
  if (
    !(mat instanceof THREE.MeshStandardMaterial) ||
    mat.map ||
    mat.normalMap ||
    mat.vertexColors
  )
    return;
  const name = mat.name.toLowerCase();
  mat.metalness = 0;
  mat.flatShading = false;
  mat.roughness = /bone|skeletal|dentine/.test(name)
    ? 0.74
    : /cartilage|connective|cornea|bursa/.test(name)
      ? 0.31
      : /tendon|ligament|fascia|teeth/.test(name)
        ? 0.44
        : /arter|vein|venous|cardiac|organ|reproductive|digestive|mucosa/.test(
              name
            )
          ? 0.42
          : /skin|integumentary/.test(name)
            ? 0.65
            : /nerve|brain|nervous/.test(name)
              ? 0.53
              : 0.57;
}
