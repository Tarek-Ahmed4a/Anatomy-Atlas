import type { Object3D } from 'three';

// The source GLB wraps multi-material meshes in named groups with generic children.
// Match complete nodes before their children so the original primitive cannot reappear
// when a layer is re-enabled. Preserve fascia and septa from the original skin file.
const keepUnderSkin = /fascia|intermuscular_septum|palmar_aponeurosis/i;
const localVessels = /^(?:Superficial_external_pudendal_artery|External_pudendal_veins)_(?:Left|Right)$/i;
const localNerves = /^Genital_branch_of_genitofemoral_nerve_(?:Left|Right)$/i;
const pelvicFloor = /^(?:Pubococcygeus_muscle|Pubo-analis_muscle|Iliococcygeus_muscle|Tendinous_arch_of_levator_ani|Platysma)_(?:Left|Right)$/i;
const pelvicBones = /^(?:Hip_bone_(?:Left|Right)|Sacrum|Coccyx)(?:_\d+)?$/i;
const replacedViscera = /^(?:Jejunum|(?:Ascending|Descending|Transverse|Sigmoid)_colon|Vermiform_appendix|Meso-?appendix|(?:Omental|Free|Mesocolic)_taenia|Ureter_(?:Left|Right)|Urinary_bladder|Urethra)(?:_\d+)?$/i;

export function attachFemaleReference(root: Object3D, layer: string, reference: Object3D) {
  // Only edit the display clone. The GLTF cache is also used by the male view.
  function visit(parent: Object3D) {
    for (const child of [...parent.children]) {
      if (layer === 'integumentary' && keepUnderSkin.test(child.name)) continue;
      const replaced =
        (layer === 'visceral' && replacedViscera.test(child.name)) ||
        (layer === 'skeletal' && pelvicBones.test(child.name)) ||
        (layer === 'cardiovascular' && localVessels.test(child.name)) ||
        (layer === 'nervous' && localNerves.test(child.name)) ||
        (layer === 'muscular' && pelvicFloor.test(child.name)) ||
        (layer === 'integumentary' && child.type === 'Mesh');
      if (replaced) parent.remove(child);
      else if (child.children.length) visit(child);
    }
  }
  visit(root);
  // Keep individual tissue IDs for peeling and selection, even when the loader
  // wraps a set of parts in a group with a shared name.
  root.add(reference.clone(true));
}
