import {
  useAnatomyStore,
  useAnatomyStoreApi,
} from '../../store/useAnatomyStore';
import {
  ductReveal,
  neighborOpacity,
  supportOpacity,
  type FemaleView,
} from '../../utils/femaleReference';

const views = [
  ['body', 'Reference', 'المرجع'],
  ['pelvis', 'Pelvis', 'الحوض'],
  ['breast', 'Breast', 'الثدي'],
  ['legs', 'Legs', 'الساقان'],
  ['shared', 'Shared', 'المشترك'],
] as const;

export function FemaleStudyBar() {
  const store = useAnatomyStoreApi();
  const supports = useAnatomyStore(
    (s) => s.partOpacityOverrides['Broad ligament'] === undefined
  );
  const neighbors = useAnatomyStore(
    (s) => s.partOpacityOverrides.HRAF0524 === undefined
  );
  const ducts = useAnatomyStore(
    (s) => s.partOpacityOverrides.HRAF0008 !== undefined
  );
  const toggleGroup = (group: Record<string, number>, dim: boolean) =>
    store.setState((state) => {
      const next = { ...state.partOpacityOverrides };
      for (const [key, opacity] of Object.entries(group)) {
        if (dim) next[key] = opacity;
        else delete next[key];
      }
      return { partOpacityOverrides: next };
    });
  // Derive side-specific framing from the actual gland, in patient coordinates.
  const focusBreast = (id: string) => {
    if (!id) {
      store.getState().setFemaleView('breast');
      return;
    }
    const gland = store
      .getState()
      .anatomicalCatalog.find((part) => part.hraId === id);
    if (!gland) return;
    store.setState((state) => ({
      cameraFocusPoint: gland.worldCenter,
      cameraFocusRadius: gland.boundingRadius * 1.29,
      cameraFocusTrigger: state.cameraFocusTrigger + 1,
    }));
  };
  const sex = useAnatomyStore((s) => s.biologicalSex);
  const view = useAnatomyStore((s) => s.femaleView);
  const setView = useAnatomyStore((s) => s.setFemaleView);
  const ar = useAnatomyStore((s) => s.language === 'ar');
  const full = useAnatomyStore(
    (s) => !s.customGlbUrl && s.activeAtlasPreset === 'zanatomy-full-body'
  );
  const systems = useAnatomyStore((s) => s.activeSystems);
  const toggle = useAnatomyStore((s) => s.toggleSystem);
  if (sex !== 'female' || !full) return null;
  const notes: Record<FemaleView, string> = ar
    ? {
        body: 'مرجع HRA • تغطية جزئية للعظام والعضلات',
        pelvis: 'حوض مرجعي • الرحم وملحقاته',
        breast: 'تفاصيل الغدة دون الجلد والدهون',
        legs: 'عضلات الطرفين السفليين • عينة أنثوية مستقلة',
        shared: 'نموذج تشريحي مشترك • محاذاة تقريبية',
      }
    : {
        body: 'HRA Female  ·  Partial skeleton and muscles',
        pelvis: 'HRA Female  ·  Reproductive anatomy',
        breast: 'HRA Female  ·  Skin and fat removed',
        legs: 'Visible Human Female  ·  Separate donor study',
        shared: 'Shared anatomy  ·  Approximate alignment',
      };
  return (
    <section
      dir={ar ? 'rtl' : 'ltr'}
      aria-label="Female reference views"
      className="fixed z-30 top-[90px] md:top-[68px] left-1/2 -translate-x-1/2 flex flex-col items-center gap-1 max-w-[98vw] pointer-events-auto"
    >
      <div className="flex p-1 gap-0.5 rounded-full bg-slate-950/95 border border-slate-600/50 shadow-lg">
        {views.map(([key, en, arabic]) => (
          <button
            key={key}
            type="button"
            data-testid={'study-' + key}
            onClick={() => setView(key)}
            aria-pressed={view === key}
            className={
              'px-1.5 md:px-3 py-1.5 whitespace-nowrap rounded-full text-[11px] font-semibold transition-colors ' +
              (view === key
                ? 'bg-teal-200 text-slate-950'
                : 'text-slate-300 hover:bg-slate-700')
            }
          >
            {ar ? arabic : en}
          </button>
        ))}
      </div>
      <div className="text-[10px] text-slate-300 bg-slate-950/75 rounded-full px-3 py-1">
        {notes[view]}
      </div>
      {view === 'pelvis' && (
        <div className="flex gap-1">
          <button
            type="button"
            aria-pressed={supports}
            onClick={() => toggleGroup(supportOpacity, supports)}
            className={
              'px-2 py-1 rounded-full text-[11px] border ' +
              (supports
                ? 'border-teal-300/60 bg-teal-950 text-teal-100'
                : 'border-slate-700 bg-slate-900 text-slate-300')
            }
          >
            {ar ? 'الطيات' : 'Folds'}
          </button>
          <button
            type="button"
            aria-pressed={neighbors}
            onClick={() => toggleGroup(neighborOpacity, neighbors)}
            className={
              'px-2 py-1 rounded-full text-[11px] border ' +
              (neighbors
                ? 'border-teal-300/60 bg-teal-950 text-teal-100'
                : 'border-slate-700 bg-slate-900 text-slate-300')
            }
          >
            {ar ? 'المثانة والمستقيم' : 'Bladder & rectum'}
          </button>
          {(['skeletal', 'cardiovascular'] as const).map((k) => (
            <button
              key={k}
              type="button"
              className={
                'px-2 py-1 rounded-full text-[11px] border ' +
                (systems[k]
                  ? 'border-teal-300/60 bg-teal-950 text-teal-100'
                  : 'border-slate-700 bg-slate-900 text-slate-400')
              }
              aria-pressed={systems[k]}
              onClick={() => toggle(k)}
            >
              {k === 'skeletal'
                ? ar
                  ? 'العظام'
                  : 'Bones'
                : ar
                  ? 'الأوعية'
                  : 'Vessels'}
            </button>
          ))}
        </div>
      )}
      {view === 'legs' && (
        <div className="flex gap-1">
          {(
            [
              ['All', 'الكل', 0.7, 0.72],
              ['Hip', 'الورك', 0.838, 0.31],
              ['Knee', 'الركبة', 0.48, 0.27],
              ['Calf', 'الربلة', 0.29, 0.26],
            ] as const
          ).map(([en, arabic, y, radius]) => (
            <button
              key={en}
              type="button"
              onClick={() =>
                store.setState((s) => ({
                  cameraFocusPoint: [0, y, -0.09],
                  cameraFocusRadius: radius,
                  cameraFocusTrigger: s.cameraFocusTrigger + 1,
                }))
              }
              className="px-2 py-1 rounded-full text-[11px] border border-slate-700 bg-slate-900 text-slate-200 hover:text-teal-200"
            >
              {ar ? arabic : en}
            </button>
          ))}
        </div>
      )}
      {view === 'breast' && (
        <div dir="ltr" className="flex gap-1">
          {(
            [
              ['HRAF0018', 'Right', 'يمين'],
              ['', 'Both', 'الجانبان'],
              ['HRAF0008', 'Left', 'يسار'],
            ] as const
          ).map(([id, en, arabic]) => (
            <button
              key={en}
              type="button"
              onClick={() => focusBreast(id)}
              className="px-2 py-1 rounded-full text-[11px] border border-slate-700 bg-slate-900 text-slate-200 hover:text-teal-200"
            >
              {ar ? arabic : en}
            </button>
          ))}
          <button
            type="button"
            aria-pressed={ducts}
            onClick={() => toggleGroup(ductReveal, !ducts)}
            className={
              'px-2 py-1 rounded-full text-[11px] border ' +
              (ducts
                ? 'border-teal-300/60 bg-teal-950 text-teal-100'
                : 'border-slate-700 bg-slate-900 text-slate-300')
            }
          >
            {ar ? 'إظهار القنوات' : 'Reveal ducts'}
          </button>
        </div>
      )}
    </section>
  );
}
