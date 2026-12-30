// Applied only to opaque, untextured materials in the shared anatomy atlas.
// Keep the source hue as the underlying signal. These are teaching colours.
import type { AnatomicalSystem } from '../store/useAnatomyStore';

const finishes = {
  artery: ['#c74243', .58, .44],
  vein: ['#426ba1', .58, .46],
  lymph: ['#4dae87', .80, .54],
  nerve: ['#efc868', .40, .54],
  cartilage: ['#a3c5c4', .42, .60],
  bone: ['#efdfc0', .29, .73],
  tendon: ['#dbd4c3', .60, .62],
  muscle: ['#b25044', .40, .54],
  skin: ['#d9ab91', .16, .69],
  duct: ['#f4dfb6', .53, .51],
  gland: ['#c57686', .50, .58],
  fat: ['#e5b77f', .36, .72],
  kidney: ['#a54846', .43, .48],
  liver: ['#8f4741', .35, .48],
} as const;

export function atlasFinish(system: AnatomicalSystem, hint: string) {
  const name = hint.replace(/[_-]/g, ' ').toLowerCase();
  if (/lymphatic|axillary nodes|iliac nodes|lumbar nodes/.test(name)) return finishes.lymph;
  if (system === 'cardiovascular') {
    if (/vein|venous|vena cava/.test(name)) return finishes.vein;
    if (/arter|aorta/.test(name)) return finishes.artery;
  }
  if (system === 'nervous' && /nerve|intercostal branch|pudendal branch/.test(name)) return finishes.nerve;
  if (system === 'skeletal') {
    if (/cartilage|meniscus/.test(name)) return finishes.cartilage;
    if (/ligament|membrane|capsule|disc/.test(name)) return undefined;
    return finishes.bone;
  }
  if (system === 'muscular') {
    if (/tendon|tendinous|fascia|aponeurosis|ligament/.test(name)) return finishes.tendon;
    if (/muscle|sphincter|pectoralis|deltoid|biceps|triceps/.test(name)) return finishes.muscle;
  }
  if (system === 'integumentary' && /skin/.test(name)) return finishes.skin;
  if (system === 'visceral') {
    if (/lactiferous/.test(name)) return finishes.duct;
    if (/mammary lobes/.test(name)) return finishes.gland;
    if (/adipose/.test(name)) return finishes.fat;
    if (/^((left|right) )?kidney\b/.test(name)) return finishes.kidney;
    if (/^liver\b/.test(name)) return finishes.liver;
  }
  return undefined;
}
