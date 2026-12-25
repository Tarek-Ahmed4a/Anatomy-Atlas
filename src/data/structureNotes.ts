import type { AnatomicalClinicalProfile } from '../types/medicalData';
import type { AnatomicalPartInfo } from '../utils/anatomyParser';

const muscles: Record<
  string,
  {
    ar: string;
    code: string;
    origin: string;
    insertion: string;
    nerve: string;
    action: string;
    actionAr: string;
    reference: string;
    supply?: string;
    drainage?: string;
  }
> = {
  'biceps femoris': {
    ar: 'العضلة ذات الرأسين الفخذية',
    code: 'A04.7.02.032',
    origin:
      'Long head from ischial tuberosity. Short head from linea aspera and lateral supracondylar line of the femur.',
    insertion: 'Head of fibula',
    nerve:
      'Tibial division of sciatic nerve (long head) and common fibular division (short head)',
    action:
      'Flexes the knee and laterally rotates the flexed leg. Only the long head extends the hip.',
    actionAr:
      'تثني الركبة وتدير الساق للخارج عند ثنيها. الرأس الطويل وحده يساهم في بسط الورك.',
    supply:
      'Perforating branches of the deep femoral artery with distal popliteal contributions',
    drainage: 'Deep thigh veins draining to the deep femoral and femoral veins',
    reference: 'https://www.ncbi.nlm.nih.gov/books/NBK546688/',
  },
  gastrocnemius: {
    ar: 'العضلة التوأمية (بطن الساق)',
    code: 'A04.7.02.044',
    origin: 'Medial and lateral condylar regions of the femur',
    insertion: 'Posterior calcaneus via the calcaneal tendon',
    nerve: 'Tibial nerve',
    supply: 'Sural branches of the popliteal artery',
    drainage: 'Gastrocnemius veins, usually to the popliteal vein',
    action: 'Plantarflexes the ankle and assists knee flexion.',
    actionAr: 'تثني القدم باتجاه باطنها وتساعد على ثني الركبة.',
    reference: 'https://www.ncbi.nlm.nih.gov/books/NBK532946/',
  },
  popliteus: {
    ar: 'العضلة المأبضية',
    code: 'A04.7.02.050',
    origin: 'Lateral femoral condyle',
    insertion: 'Posterior tibia above the soleal line',
    nerve: 'Tibial nerve',
    action:
      'Helps unlock the knee. It rotates the free tibia medially or the femur laterally on a fixed tibia.',
    actionAr:
      'تساعد في فك قفل الركبة. تدير الظنبوب للداخل عند تحرر القدم أو عظم الفخذ للخارج عند ثبات الظنبوب.',
    reference: 'https://www.ncbi.nlm.nih.gov/books/NBK526084/',
  },
  'adductor brevis': {
    ar: 'العضلة المقربة القصيرة',
    code: 'A04.7.02.027',
    origin: 'Body and inferior ramus of pubis',
    insertion: 'Proximal linea aspera and pectineal line of femur',
    nerve: 'Obturator nerve',
    action: 'Adducts the thigh and assists hip flexion.',
    actionAr: 'تقرّب الفخذ وتساعد في ثني الورك.',
    reference: 'https://www.ncbi.nlm.nih.gov/books/NBK500008/',
  },
  coracobrachialis: {
    ar: 'العضلة الغرابية العضدية',
    code: 'A04.6.02.017',
    origin: 'Coracoid process of scapula',
    insertion: 'Middle third of medial humerus',
    nerve: 'Musculocutaneous nerve',
    action: 'Flexes and adducts the arm at the shoulder.',
    actionAr: 'تثني الذراع وتقرّبها عند مفصل الكتف.',
    reference: 'https://www.ncbi.nlm.nih.gov/books/NBK554420/',
  },
  'gluteus minimus': {
    ar: 'العضلة الألوية الصغرى',
    code: 'A04.7.02.008',
    origin: 'External ilium between the anterior and inferior gluteal lines',
    insertion: 'Anterior facet of greater trochanter',
    nerve: 'Superior gluteal nerve',
    action:
      'Abducts and helps internally rotate the thigh and stabilizes the pelvis during gait.',
    actionAr: 'تبعّد الفخذ وتساعد على تدويره للداخل وتثبّت الحوض أثناء المشي.',
    reference: 'https://pmc.ncbi.nlm.nih.gov/articles/PMC8298339/',
  },
};
export function muscleRecord(name: string) {
  const key = name
    .toLowerCase()
    .replace(/[_().-]/g, ' ')
    .replace(/\b(left|right|muscle)\b/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return Object.hasOwnProperty.call(muscles, key)
    ? { key, ...muscles[key] }
    : null;
}

type Note = [string, string, string, string];
const notes = new Map<number, Note>();
function note(
  ids: number[],
  ar: string,
  enText: string,
  arText: string,
  ref = 'NBK538435'
) {
  for (const id of ids)
    notes.set(id, [
      ar,
      enText,
      arText,
      'https://www.ncbi.nlm.nih.gov/books/' + ref + '/',
    ]);
}
note(
  [524],
  'المستقيم',
  'The rectum lies behind the vagina. Rotate to a side view to compare their courses.',
  'يقع المستقيم خلف المهبل. أدر النموذج جانبياً لمقارنة مساريهما.'
);
note(
  [609],
  'قبة المثانة',
  'Upper region of the bladder, anterior to the uterus.',
  'الجزء العلوي من المثانة أمام الرحم.',
  'NBK531465'
);
note(
  [610],
  'العضلات الملساء لعنق المثانة',
  'Smooth muscle surrounding the bladder outlet.',
  'عضلات ملساء تحيط بمخرج المثانة.',
  'NBK531465'
);
note(
  [611],
  'قاعدة المثانة',
  'Posterior bladder surface adjacent to the anterior vaginal wall.',
  'السطح الخلفي للمثانة المجاور للجدار الأمامي للمهبل.',
  'NBK531465'
);
note(
  [612],
  'مثلث المثانة',
  'Area between the two ureteric openings and the internal urethral opening.',
  'منطقة بين فتحتي الحالبين والفتحة الداخلية للإحليل.',
  'NBK531465'
);
note(
  [613, 614],
  'فتحة الحالب',
  'Opening through which urine enters the bladder from the ureter.',
  'فتحة يدخل منها البول إلى المثانة من الحالب.',
  'NBK531465'
);
note(
  [406],
  'المهبل',
  'Muscular canal between the cervix and the vaginal opening, anterior to the rectum.',
  'قناة عضلية تمتد من عنق الرحم إلى فتحة المهبل أمام المستقيم.',
  'NBK607451'
);
note(
  [407],
  'الوصلة العنقية المهبلية',
  'Junction of the cervix and upper vagina.',
  'منطقة اتصال عنق الرحم بأعلى المهبل.'
);
note(
  [408, 415],
  'أمبولة البوق الرحمي',
  'Wider segment of the uterine tube where fertilization usually occurs.',
  'الجزء المتسع من البوق الرحمي حيث يحدث الإخصاب عادةً.'
);
note(
  [409, 414],
  'برزخ البوق الرحمي',
  'Narrow segment of the uterine tube near the uterus.',
  'جزء ضيق من البوق الرحمي بالقرب من الرحم.'
);
note(
  [410, 413],
  'خملات البوق الرحمي',
  'Fingerlike projections around the abdominal end of the uterine tube.',
  'زوائد إصبعية عند النهاية البطنية للبوق الرحمي.'
);
note(
  [411, 412],
  'قمع البوق الرحمي',
  'Funnel-shaped distal portion of the uterine tube near the ovary.',
  'طرف البوق الرحمي القمعي القريب من المبيض.'
);
note(
  [416],
  'الجيب المثاني الرحمي',
  'Peritoneal recess between bladder and uterus.',
  'جيب صفاقي بين المثانة والرحم.'
);
note(
  [417, 418],
  'الرباط المستدير للرحم',
  'Extends from the uterus through the inguinal canal toward the labium majus.',
  'يمتد من الرحم عبر القناة الأربية نحو الشفر الكبير.',
  'NBK493215'
);
note(
  [419, 420],
  'الرباط الرحمي العجزي',
  'Supports the cervix and upper vagina toward the sacrum.',
  'يدعم عنق الرحم وأعلى المهبل باتجاه العجز.',
  'NBK493215'
);
note(
  [421, 422],
  'الرباط الأساسي للرحم',
  'Supports the cervix and upper vagina from the lateral pelvic wall.',
  'يدعم عنق الرحم وأعلى المهبل من الجدار الجانبي للحوض.',
  'NBK493215'
);
note(
  [423, 424],
  'الرباط المعلق للمبيض',
  'Carries ovarian vessels between the lateral pelvic wall and ovary.',
  'يحمل الأوعية المبيضية بين جدار الحوض الجانبي والمبيض.',
  'NBK493215'
);
note(
  [425, 426],
  'الرباط المبيضي',
  'Connects the ovary to the uterus.',
  'يربط المبيض بالرحم.',
  'NBK493215'
);
note(
  [427],
  'الرباط العريض للرحم',
  'Double layer of peritoneum extending laterally from the uterus.',
  'طيتان من الصفاق تمتدان من جانبي الرحم.',
  'NBK499943'
);
note(
  [428, 429],
  'مسراق البوق',
  'Part of the broad ligament associated with the uterine tube.',
  'جزء من الرباط العريض يرتبط بالبوق الرحمي.',
  'NBK499943'
);
note(
  [430, 431],
  'مسراق المبيض',
  'Short fold connecting the ovary to the broad ligament.',
  'طية قصيرة تربط المبيض بالرباط العريض.',
  'NBK499943'
);
note(
  [432, 433],
  'المبيض',
  'Gonad that produces oocytes and secretes sex hormones.',
  'غدة تناسلية تنتج البويضات وتفرز الهرمونات الجنسية.',
  'NBK607451'
);
note(
  [434],
  'الفوهة البطنية للبوق الرحمي',
  'Opening of the uterine tube into the peritoneal cavity.',
  'فتحة البوق الرحمي على التجويف الصفاقي.'
);
note(
  [435],
  'جسم الرحم',
  'Main muscular portion above the cervix.',
  'الجزء العضلي الرئيسي فوق عنق الرحم.'
);
note(
  [436],
  'قاع الرحم',
  'Rounded upper part above the entrances of the uterine tubes.',
  'القسم العلوي المستدير فوق مدخلي البوقين الرحميين.'
);
note(
  [437],
  'قرنا الرحم',
  'Upper lateral corners near the uterine tubes.',
  'الزاويتان العلويتان الجانبيتان قرب البوقين الرحميين.'
);
note(
  [438],
  'الجزء السفلي من الرحم',
  'Lower portion of the uterus adjacent to the cervix.',
  'جزء الرحم السفلي المجاور لعنق الرحم.'
);
note(
  [439],
  'الجدار الخلفي للرحم',
  'Uterine wall facing the rectouterine pouch.',
  'جدار الرحم المواجه للجيب المستقيمي الرحمي.'
);
note(
  [440],
  'الجدار الأمامي للرحم',
  'Uterine wall facing the bladder.',
  'جدار الرحم المواجه للمثانة.'
);
note(
  [441],
  'عنق الرحم',
  'Lower portion of the uterus projecting into the vagina.',
  'الجزء السفلي من الرحم الذي يبرز داخل المهبل.'
);
note(
  [442],
  'الفوهة الداخلية لعنق الرحم',
  'Opening between the uterine cavity and cervical canal.',
  'فتحة تصل تجويف الرحم بقناة عنق الرحم.'
);
note(
  [443],
  'الفوهة الخارجية لعنق الرحم',
  'Opening between the cervical canal and vagina.',
  'فتحة تصل قناة عنق الرحم بالمهبل.'
);
note(
  [629, 630],
  'الشريان الرحمي',
  'Arterial supply to the uterus.',
  'شريان يمد الرحم بالدم.',
  'NBK532980'
);
note(
  [631, 632],
  'الوريد الرحمي',
  'Venous drainage of the uterus.',
  'يصرّف الدم الوريدي من الرحم.',
  'NBK532980'
);
note(
  [5, 13],
  'حديبات الهالة',
  'Small elevations of the areola.',
  'بروزات صغيرة على هالة الثدي.',
  'NBK519575'
);
note(
  [6, 14],
  'حلمة الثدي',
  'Site of the openings of the lactiferous ducts.',
  'موضع فتحات القنوات اللبنية.',
  'NBK519575'
);
note(
  [7, 15],
  'هالة الثدي',
  'Pigmented area surrounding the nipple.',
  'منطقة مصطبغة تحيط بحلمة الثدي.',
  'NBK519575'
);
note(
  [8, 18],
  'فصوص الغدة الثديية',
  'Glandular subdivisions draining into a branching duct system.',
  'أقسام غدية تصب في شبكة متفرعة من القنوات.',
  'NBK519575'
);
note(
  [9, 17],
  'القنوات اللبنية',
  'Ducts carrying milk toward the nipple.',
  'قنوات تنقل الحليب نحو الحلمة.',
  'NBK519575'
);
note(
  [10, 16],
  'الجيوب اللبنية في النموذج',
  'Duct enlargement shown in this model. Duct anatomy varies.',
  'اتساع قنوي ممثل في هذا النموذج، وقد يختلف شكل القنوات بين الأفراد.',
  'NBK519575'
);
note(
  [11, 19],
  'الأربطة المعلقة للثدي',
  'Fibrous bands providing structural support to the breast.',
  'حزم ليفية تساعد في دعم الثدي.',
  'NBK519575'
);

export function structureNote(
  part: AnatomicalPartInfo
): AnatomicalClinicalProfile | null {
  let muscle = part.system === 'muscular' ? muscleRecord(part.cleanName) : null;
  const head =
    part.system === 'muscular' &&
    /^(short|long|medial|lateral) head of (biceps femoris|gastrocnemius)$/i.exec(
      part.cleanName
        .toLowerCase()
        .replace(/^(left|right) | (left|right)$/g, '')
        .replace(/ muscle$/, '')
    );
  if (head) {
    const whole = muscleRecord(head[2])!;
    const heads: Record<string, [string, string, string, string]> = {
      short: [
        'A04.7.02.034',
        'القصير',
        'breve',
        'Linea aspera and lateral supracondylar line of femur',
      ],
      long: ['A04.7.02.033', 'الطويل', 'longum', 'Ischial tuberosity'],
      lateral: [
        'A04.7.02.045',
        'الوحشي',
        'laterale',
        'Lateral condylar region of femur',
      ],
      medial: [
        'A04.7.02.046',
        'الإنسي',
        'mediale',
        'Medial condylar region of femur',
      ],
    };
    const [code, ar, latin, origin] = heads[head[1]];
    const thigh = head[2] === 'biceps femoris';
    if (thigh === ['short', 'long'].includes(head[1])) {
      muscle = {
        ...whole,
        code,
        origin,
        ar: 'الرأس ' + ar + ' ل' + whole.ar.replace(/^ال/, 'ل'),
        key:
          'Caput ' +
          latin +
          (thigh ? ' musculi bicipitis femoris' : ' musculi gastrocnemii'),
      };
      if (thigh) {
        muscle.nerve =
          head[1] === 'short'
            ? 'Common fibular division of sciatic nerve'
            : 'Tibial division of sciatic nerve';
        if (head[1] === 'short') {
          muscle.action =
            'Flexes the knee and laterally rotates the flexed leg.';
          muscle.actionAr = 'يثني الركبة ويدير الساق المثنية للخارج.';
        }
      }
    }
  }
  const study = part.hraId?.startsWith("HRAF") ? notes.get(Number(part.hraId.slice(4))) : null;

  const side =
    part.laterality === 'Left'
      ? ' (يسار)'
      : part.laterality === 'Right'
        ? ' (يمين)'
        : '';
  const unknown = '—';
  if (
    part.system === 'skeletal' &&
    part.cleanName
      .toLowerCase()
      .replace(/^(left|right) | (left|right)$/g, '') === 'tibia'
  ) {
    return {
      id: part.rawName,
      system: part.system,
      laterality: part.laterality,
      source: 'structure-note',
      cleanNameEn: part.cleanName,
      cleanNameAr: 'الظنبوب' + side,
      latinName: 'Tibia',
      ta98Code: 'A02.5.06.001',
      summaryEn:
        'Medial weight-bearing bone of the leg, between the knee and the ankle.',
      summaryAr: 'عظم الساق الإنسي الحامل للوزن بين الركبة والكاحل.',
      primaryFunctionEn: 'Transfers load from the femur to the talus.',
      primaryFunctionAr: 'ينقل الحمل من عظم الفخذ إلى عظم الكاحل.',
      arterialSupply:
        'Nutrient artery of the tibia, metaphyseal and periosteal vessels',
      venousDrainage:
        'Intraosseous venous networks draining through cortical and periosteal vessels',
      innervation:
        'Sensory and sympathetic fibers, especially in the periosteum',
      clinicalNotesEn: unknown,
      clinicalNotesAr: unknown,
      referenceUrl: 'https://pmc.ncbi.nlm.nih.gov/articles/PMC7230153/',
    };
  }
  if (!muscle && !study) return null;
  return {
    id: part.rawName,
    system: part.system,
    laterality: part.laterality,
    source: 'structure-note',
    cleanNameEn: part.cleanName,
    cleanNameAr: (muscle?.ar ?? study![0]) + side,
    latinName: muscle
      ? head
        ? muscle.key
        : 'Musculus ' + muscle.key
      : part.latinName,
    ta98Code: muscle?.code ?? part.ta98Code,
    summaryEn: muscle ? muscle.origin + ' → ' + muscle.insertion : study![1],
    summaryAr: muscle ? muscle.ar + side : study![2],
    primaryFunctionEn: muscle?.action ?? unknown,
    primaryFunctionAr: muscle?.actionAr ?? unknown,
    origin: muscle?.origin,
    insertion: muscle?.insertion,
    action: muscle?.action,
    innervation: muscle?.nerve ?? unknown,
    arterialSupply: muscle?.supply ?? unknown,
    venousDrainage: muscle?.drainage ?? unknown,
    clinicalNotesAr: unknown,
    clinicalNotesEn: unknown,
    referenceUrl: muscle?.reference ?? study![3],
  };
}
