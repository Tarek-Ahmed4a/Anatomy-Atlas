import type { AnatomicalSystem, AnatomyState } from '../store/useAnatomyStore';
import assets from '../data/femaleAssets.json';

export type FemaleView = 'body' | 'pelvis' | 'breast' | 'shared';
export const femaleLayers = assets.map((asset) => ({
  ...asset,
  system: asset.system as AnatomicalSystem,
  id: 'hra-female-' + asset.system,
  uid: 'hra-female-' + asset.system,
  localPath: '/models/hra-female/' + asset.fileName,
  author: 'Kristen Browne & Heidi Schlehlein',
  authorUsername: 'HuBMAP',
  license: 'CC BY 4.0',
  title: 'HRA Female • ' + asset.system,
  viewerUrl: 'https://lod.humanatlas.io/ref-organ/united-female/v1.10',
  alignment: {
    isFullBody: true,
    useSharedOrigin: true,
    sharedScale: 1,
    sharedOffset: [0, 0, 0] as [number, number, number],
    targetHeight: 1.658,
    targetCenter: [0, 0.829, -0.06] as [number, number, number],
  },
}));

export function nativeFemale(
  s: Pick<
    AnatomyState,
    'biologicalSex' | 'activeAtlasPreset' | 'customGlbUrl' | 'femaleView'
  >
) {
  return (
    s.biologicalSex === 'female' &&
    s.activeAtlasPreset === 'zanatomy-full-body' &&
    !s.customGlbUrl &&
    s.femaleView !== 'shared'
  );
}

// IDs are local to the pinned HRA conversion. Do not infer identity from proximity.
export function includeFemalePart(id: string, view: FemaleView) {
  const n = Number(id.slice(4));
  if (view === 'breast') return n >= 4 && n <= 19 && n !== 4 && n !== 12;
  if (view === 'pelvis')
    return (
      n === 524 ||
      (n >= 609 && n <= 614) ||
      (n >= 406 && n <= 443) ||
      (n >= 629 && n <= 632) ||
      (n >= 825 && n <= 830) ||
      (n >= 956 && n <= 963)
    );
  return true;
}

export function femaleScene(
  view: FemaleView,
  s: AnatomyState
): Partial<AnatomyState> {
  const pelvis = view === 'pelvis',
    breast = view === 'breast',
    body = view === 'body';
  const focus = pelvis || breast;
  return {
    femaleView: view,
    biologicalSex: 'female',
    searchQuery: '',
    activeSystems: {
      skeletal: !breast,
      muscular: view === 'shared',
      visceral: !breast,
      cardiovascular: pelvis,
      nervous: body,
      integumentary: breast || body,
    },
    systemOpacity: {
      skeletal: pelvis ? 0.2 : 1,
      muscular: 1,
      visceral: 1,
      cardiovascular: 1,
      nervous: 1,
      integumentary: body ? 0.24 : 1,
    },
    anatomicalCatalog: [],
    baseCatalogParts: [],
    supplementalCatalogParts: [],
    selectedPart: null,
    selectedMeshId: null,
    selectedAnatomicalName: null,
    hoveredPart: null,
    hoveredAnatomicalName: null,
    medicalProfile: null,
    isLoadingMedicalData: false,
    isolatedPartId: null,
    hiddenPartIds: [],
    partOpacityOverrides: pelvis
      ? { ...supportOpacity, ...neighborOpacity }
      : {},
    xrayGhostMode: false,
    explodeFactor: 0,
    showSurgicalLandmarks: false,
    activePartLandmarks: [],
    focusedLandmarkId: null,
    slicing: { ...s.slicing, enabled: false, offset: 0 },
    mobileSheetSnap: 'half',
    cameraFocusPoint: pelvis
      ? [-0.01, 0.822, -0.07]
      : breast
        ? [0, 1.21, 0.035]
        : null,
    cameraFocusRadius: pelvis ? 0.176 : breast ? 0.19 : null,
    cameraFocusTrigger: s.cameraFocusTrigger + Number(focus),
    cameraTarget: [0, 0.93, -0.04],
    resetViewCounter: s.resetViewCounter + Number(!focus),
  };
}

export const supportOpacity: Record<string, number> = {
  'Broad ligament': 0.14,
  'Uterovesical pouch': 0.12,
  'Mesosalpinx (left)': 0.22,
  'Mesosalpinx (right)': 0.22,
  'Mesovarium (left)': 0.22,
  'Mesovarium (right)': 0.22,
};

export const neighborOpacity: Record<string, number> = {
  HRAF0524: 0.23,
  HRAF0609: 0.14,
  HRAF0610: 0.17,
  HRAF0611: 0.14,
  HRAF0612: 0.17,
  HRAF0613: 0.22,
  HRAF0614: 0.22,
};
export const ductReveal: Record<string, number> = {
  HRAF0008: 0.16,
  HRAF0018: 0.16,
  HRAF0007: 0.18,
  HRAF0015: 0.18,
  HRAF0011: 0.14,
  HRAF0019: 0.14,
};
