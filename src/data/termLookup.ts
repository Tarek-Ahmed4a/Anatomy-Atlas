import extra from './qualifiedTerms.json';
import rows from './atlasTerms.json';
const specific: Record<string, string[]> = extra;
const index: Record<string, string[]> = rows;

// Only assign these terms inside the appropriate system. For example, the
// surface region of the palm and the palm as a body part have separate IDs.
const qualified: Record<string, Record<string, [string, string]>> = {
  integumentary: {
    palm: ['A01.2.07.022', 'Palma'],
    'dorsum of foot': ['A01.2.08.024', 'Dorsum pedis'],
    'femoral triangle': ['A01.2.08.008', 'Trigonum femoris'],
  },
  skeletal: {
    'sesamoid bones of hand': ['A02.4.11.001', 'Ossa sesamoidea'],
    'sesamoid bones of foot': ['A02.5.19.001', 'Ossa sesamoidea'],
    'sphenoid bone': ['A02.1.05.001', 'Os sphenoidale'],
  },
  muscular: {
    'short head of biceps femoris': [
      'A04.7.02.034',
      'Caput breve musculi bicipitis femoris',
    ],
    'long head of biceps femoris': [
      'A04.7.02.033',
      'Caput longum musculi bicipitis femoris',
    ],
    'lateral head of gastrocnemius': [
      'A04.7.02.045',
      'Caput laterale musculi gastrocnemii',
    ],
    'medial head of gastrocnemius': [
      'A04.7.02.046',
      'Caput mediale musculi gastrocnemii',
    ],
    'transverse part of trapezius': [
      'A04.3.01.003',
      'Pars transversa musculi trapezii',
    ],
    'ascending part of trapezius': [
      'A04.3.01.004',
      'Pars ascendens musculi trapezii',
    ],
    'descending part of trapezius': [
      'A04.3.01.002',
      'Pars descendens musculi trapezii',
    ],
    'superficial part of masseter': [
      'A04.1.04.003',
      'Pars superficialis musculi masseteris',
    ],
    'deep part of masseter': [
      'A04.1.04.004',
      'Pars profunda musculi masseteris',
    ],
  },
};
export function atlasTerm(label: string, system?: string) {
  const key = label
    .toLowerCase()
    .replace(/[._()-]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const base = key
    .replace(/^(?:left|right) | (?:left|right)$/g, '')
    .replace(/ muscle$/, '');
  if (system === 'skeletal') {
    const phalanx =
      /^(proximal|middle|distal) phalanx of (first|second|third|fourth|fifth) (?:finger of (hand|foot)|toe)$/.exec(
        base
      );
    if (phalanx && !(phalanx[1] === 'middle' && phalanx[2] === 'first')) {
      const kind =
        phalanx[1] === 'proximal' ? 2 : phalanx[1] === 'middle' ? 3 : 4;
      return {
        code: (phalanx[3] === 'hand' ? 'A02.4.10.00' : 'A02.5.18.00') + kind,
        latin: 'Phalanx ' + ['', '', 'proximalis', 'media', 'distalis'][kind],
      };
    }
  }
  const section = system && qualified[system];
  if (section && Object.prototype.hasOwnProperty.call(section, base))
    return { code: section[base][0], latin: section[base][1] };
  // These matches are reviewed full names qualified by system. Do not
  // transfer a code between laterally distinct lobes or paired bronchi.
  const lookupKey = system + ':' + (/segment of liver/.test(key) ? key : base);
  if (Object.prototype.hasOwnProperty.call(specific, lookupKey)) {
    const [code, latin] = specific[lookupKey];
    return { code, latin };
  }
  const exact =
    (Object.prototype.hasOwnProperty.call(index, key)
      ? index[key]
      : undefined) ??
    (Object.prototype.hasOwnProperty.call(index, base)
      ? index[base]
      : undefined);
  return exact ? { code: exact[0], latin: exact[1] } : undefined;
}
