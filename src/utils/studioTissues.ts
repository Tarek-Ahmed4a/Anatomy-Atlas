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
  // A non-directional surface finish only. Never generate anatomical fibers.
  mat.onBeforeCompile = addSurfaceFinish;
  mat.customProgramCacheKey = studioKey;
}

const studioKey = () => 'atlas-matte-grain-1';

function addSurfaceFinish(shader: THREE.WebGLProgramParametersWithUniforms) {
  // Position in metres, with translation removed so the pattern stays attached
  // to the mesh during orbit and explode. No UV seams or image downloads.
  shader.vertexShader =
    'varying vec3 vStudioPoint;\n' +
    shader.vertexShader.replace(
      '#include <project_vertex>',
      '#include <project_vertex>\n vStudioPoint = mat3(modelMatrix) * transformed;'
    );
  shader.fragmentShader =
    `
    varying vec3 vStudioPoint;
    float atlasHash(vec3 p) {
      p = fract(p * vec3(0.1031,0.1030,0.0973));
      p += dot(p,p.yzx+33.33);
      return fract((p.x+p.y)*p.z);
    }
    float atlasNoise(vec3 p) {
      vec3 i=floor(p);
      vec3 f=fract(p);
      f=f*f*(3.0-2.0*f);
      const vec3 d=vec3(1.,0.,1.);
      return mix(
        mix(mix(atlasHash(i),atlasHash(i+d.xyy),f.x),
            mix(atlasHash(i+d.yxy),atlasHash(i+d.xxy),f.x),f.y),
        mix(mix(atlasHash(i+d.yyx),atlasHash(i+d.xyx),f.x),
            mix(atlasHash(i+d.yxx),atlasHash(i+d.xxx),f.x),f.y),f.z)-0.5;
    }
  ` +
    shader.fragmentShader.replace(
      '#include <roughnessmap_fragment>',
      `
    #include <roughnessmap_fragment>
    vec3 atlasP = vStudioPoint * 620.0;
    float footprint = max(length(dFdx(atlasP)),length(dFdy(atlasP)));
    float detail = 1.0 - smoothstep(0.20,0.85,footprint);
    if(detail>0.0) {
      float grain=atlasNoise(atlasP)*detail;
      roughnessFactor=clamp(roughnessFactor+0.14*grain,0.24,0.92);
      diffuseColor.rgb *= 1.0 + 0.12*grain;
    }
  `
    );
}

// THREE.Material.clone() omits compile hooks. Preserve this one for selection
// and opacity variants without binding imported shaders to different objects.
export function cloneTissue<T extends THREE.Material>(mat: T): T {
  const cloned = mat.clone();
  if (mat.customProgramCacheKey === studioKey) {
    cloned.onBeforeCompile = addSurfaceFinish;
    cloned.customProgramCacheKey = studioKey;
  }
  return cloned;
}
