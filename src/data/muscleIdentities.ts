// Identifiers follow IFAA Terminologia Anatomica 1998, chapter 4.
// https://ifaa.unifr.ch/Public/EntryPage/TA98%20Tree/TA98%20EN/04%20TA98%20EN.htm
// Keep the exact structure separate from a related muscle or a parent group.
interface MuscleIdentity {
  name: string;
  arabic: string;
  code: string;
  latin?: string;
  action: string;
  actionAr: string;
  origin?: string;
  insertion?: string;
  nerve?: string;
  artery?: string;
}

const muscles: MuscleIdentity[] = [
  {
    name: 'Adductor brevis', arabic: 'العضلة المقربة القصيرة', code: 'A04.7.02.027',
    action: 'Adducts the thigh and assists hip flexion.',
    actionAr: 'تقرّب الفخذ وتساعد على ثني مفصل الورك.',
  },
  {
    name: 'Gluteus minimus', arabic: 'العضلة الألوية الصغرى', code: 'A04.7.02.008',
    action: 'Abducts and medially rotates the thigh and steadies the pelvis during single-leg stance.',
    actionAr: 'تُبعد الفخذ وتديره للداخل وتثبّت الحوض عند الوقوف على ساق واحدة.',
  },
  {
    name: 'Teres minor', arabic: 'العضلة المدورة الصغرى', code: 'A04.6.02.010',
    action: 'Rotates the arm laterally and stabilizes the humeral head in the glenoid.',
    actionAr: 'تدير العضد للخارج وتساعد على تثبيت رأسه في التجويف الحقاني.',
  },
  {
    name: 'Rhomboid minor', arabic: 'العضلة المعينية الصغرى', code: 'A04.3.01.008',
    latin: 'Musculus rhomboideus minor',
    action: 'Retracts the scapula, assists downward rotation and holds it against the thoracic wall.',
    actionAr: 'تسحب لوح الكتف نحو العمود الفقري وتساعد على دورانه لأسفل وتثبيته على جدار الصدر.',
  },
  {
    name: 'Coracobrachialis', arabic: 'العضلة الغرابية العضدية', code: 'A04.6.02.017',
    action: 'Flexes and adducts the arm at the shoulder.',
    actionAr: 'تثني العضد وتقرّبه عند مفصل الكتف.',
  },
  {
    name: 'Popliteus', arabic: 'العضلة المأبضية', code: 'A04.7.02.050',
    action: 'Unlocks the extended knee by rotating the free tibia medially or the femur laterally over a fixed tibia.',
    actionAr: 'تبدأ ثني الركبة الممدودة بتدوير الظنبوب الحر للداخل أو عظم الفخذ للخارج عند ثبات الظنبوب.',
  },
  {
    name: 'Fibularis brevis', arabic: 'العضلة الشظوية القصيرة', code: 'A04.7.02.042',
    action: 'Everts the foot and assists plantar flexion at the ankle.',
    actionAr: 'تقلب باطن القدم للخارج وتساعد على الثني الأخمصي عند الكاحل.',
  },
  {
    name: 'Vastus intermedius', arabic: 'العضلة المتسعة الوسطى', code: 'A04.7.02.022',
    origin: 'Anterior and lateral surfaces of the femoral shaft',
    insertion: 'Patella via the quadriceps tendon, continuing to the tibial tuberosity via the patellar ligament',
    artery: 'Lateral circumflex femoral artery',
    action: 'Extends the knee as part of the quadriceps, deep to rectus femoris.',
    actionAr: 'تقع عميقًا تحت المستقيمة الفخذية وتبسط الركبة ضمن العضلة رباعية الرؤوس.',
  },
  {
    name: 'Iliacus', arabic: 'العضلة الحرقفية', code: 'A04.7.02.003',
    action: 'Flexes the thigh at the hip together with psoas major.',
    actionAr: 'تثني الفخذ عند مفصل الورك بالاشتراك مع العضلة القطنية الكبرى.',
  },
  {
    name: 'Psoas major', arabic: 'العضلة القطنية الكبرى', code: 'A04.7.02.004',
    origin: 'Vertebral bodies and adjacent discs from T12 to L5 and lumbar transverse processes',
    insertion: 'Lesser trochanter of the femur via the iliopsoas tendon',
    nerve: 'Anterior rami of lumbar spinal nerves (L1–L3)', artery: 'Lumbar arteries',
    action: 'Flexes the hip and can assist trunk flexion with the femur fixed.',
    actionAr: 'تثني الورك ويمكن أن تساعد على ثني الجذع عند ثبات عظم الفخذ.',
  },
  {
    name: 'Psoas minor', arabic: 'العضلة القطنية الصغرى', code: 'A04.7.02.005',
    action: 'When present, assists weak flexion of the lumbar spine.',
    actionAr: 'عضلة متغيرة الوجود تساعد بدرجة بسيطة على ثني العمود الفقري القطني.',
  },
];

const byName = new Map(muscles.map(m => [m.name.toLowerCase(), {
  ...m, latinName: m.latin ?? 'Musculus ' + m.name.toLowerCase(),
}]));
byName.set('peroneus brevis', byName.get('fibularis brevis')!);

export function muscleIdentity(name: string) {
  const key = name.toLowerCase().replace(/[_.,-]+/g, ' ')
    .replace(/\b(?:right|left|muscle|musculus)\b/g, ' ').replace(/\s+/g, ' ').trim();
  return byName.get(key);
}
