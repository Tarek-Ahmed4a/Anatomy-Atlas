import rows from './atlasTerms.json';
const index: Record<string, string[]> = rows;

// Site-specific terms with ambiguous short names in TA98 are resolved only
// for the named, pinned HRA components. Never use these for imported meshes.
const context: Record<number, string> = {
  5: 'A16.0.02.014',
  13: 'A16.0.02.014',
  6: 'A16.0.02.004',
  14: 'A16.0.02.004',
  7: 'A16.0.02.012',
  15: 'A16.0.02.012',
  8: 'A16.0.02.008',
  18: 'A16.0.02.008',
  9: 'A16.0.02.010',
  17: 'A16.0.02.010',
  10: 'A16.0.02.011',
  16: 'A16.0.02.011',
  11: 'A16.0.02.015',
  19: 'A16.0.02.015',
  406: 'A09.1.04.001',
  408: 'A09.1.02.006',
  415: 'A09.1.02.006',
  409: 'A09.1.02.007',
  414: 'A09.1.02.007',
  410: 'A09.1.02.004',
  413: 'A09.1.02.004',
  411: 'A09.1.02.003',
  412: 'A09.1.02.003',
  416: 'A10.1.02.504F',
  417: 'A09.1.03.029',
  418: 'A09.1.03.029',
  419: 'A09.1.03.032',
  420: 'A09.1.03.032',
  421: 'A09.1.03.031',
  422: 'A09.1.03.031',
  423: 'A09.1.01.018F',
  424: 'A09.1.01.018F',
  425: 'A09.1.01.017',
  426: 'A09.1.01.017',
  427: 'A10.1.02.505F',
  428: 'A10.1.02.507F',
  429: 'A10.1.02.507F',
  430: 'A10.1.02.508F',
  431: 'A10.1.02.508F',
  432: 'A09.1.01.001',
  433: 'A09.1.01.001',
  434: 'A09.1.02.002',
  435: 'A09.1.03.003',
  436: 'A09.1.03.002',
  437: 'A09.1.03.004',
  441: 'A09.1.03.010',
  443: 'A09.1.03.015',
  629: 'A12.2.15.029F',
  630: 'A12.2.15.029F',
};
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
export function atlasTerm(label: string, hraId?: string, system?: string) {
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
  const exact =
    (Object.prototype.hasOwnProperty.call(index, key)
      ? index[key]
      : undefined) ??
    (Object.prototype.hasOwnProperty.call(index, base)
      ? index[base]
      : undefined);
  const id = hraId ? context[Number(hraId.slice(4))] : undefined;
  if (id && id !== exact?.[0]) return { code: id, latin: '' };
  return exact ? { code: exact[0], latin: exact[1] } : undefined;
}
