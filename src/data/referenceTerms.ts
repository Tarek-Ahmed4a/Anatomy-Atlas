// IFAA TA98 chapters 5, 8, 9, 10 and 12. Keep descriptive donor regions
// without an exact match uncoded rather than assigning the whole organ's ID.
type Entry = [arabic: string, latin?: string, code?: string];
const terms: Record<string, Entry> = {
  'mammary adipose tissue': ['النسيج الدهني للثدي'],
  'areolar tubercles': ['حديبات الهالة'],
  nipple: ['حلمة الثدي'],
  areola: ['هالة الثدي'],
  'mammary lobes': ['فصوص الغدة الثديية'],
  'main lactiferous ducts': ['القنوات اللبنية الرئيسية'],
  'main lactiferous sinuses': ['الجيوب اللبنية الرئيسية'],
  'suspensory ligaments of breast': ['الأربطة المعلقة للثدي'],
  'ilium compact bone': ['العظم الكثيف للحرقفة'],
  'ilium spongy bone': ['العظم الإسفنجي للحرقفة'],
  'pubis compact bone': ['العظم الكثيف للعانة'],
  'pubis spongy bone': ['العظم الإسفنجي للعانة'],
  'ischium compact bone': ['العظم الكثيف للإسك'],
  'ischium spongy bone': ['العظم الإسفنجي للإسك'],
  vagina: ['المهبل', 'Vagina', 'A09.1.04.001'],
  'cervicovaginal junction': ['الوصلة بين عنق الرحم والمهبل'],
  'ampulla of uterine tube': ['أمبولة البوق الرحمي', 'Ampulla tubae uterinae', 'A09.1.02.006'],
  'isthmus of uterine tube': ['برزخ البوق الرحمي', 'Isthmus tubae uterinae', 'A09.1.02.007'],
  'fimbriae of uterine tube': ['خملات البوق الرحمي', 'Fimbriae tubae uterinae', 'A09.1.02.004'],
  'uterine tube infundibulum': ['قمع البوق الرحمي', 'Infundibulum tubae uterinae', 'A09.1.02.003'],
  'round ligament of uterus': ['الرباط المدور للرحم', 'Ligamentum teres uteri', 'A09.1.03.029'],
  'uterosacral ligament': ['الرباط الرحمي العجزي', 'Ligamentum rectouterinum', 'A09.1.03.032'],
  'cardinal ligament of uterus': ['الرباط الرئيسي للرحم', 'Ligamentum cardinale', 'A09.1.03.031'],
  'suspensory ligament of ovary': ['الرباط المعلق للمبيض', 'Ligamentum suspensorium ovarii', 'A09.1.01.018'],
  'ovarian ligament': ['رباط المبيض', 'Ligamentum ovarii proprium', 'A09.1.01.017'],
  'broad ligament': ['الرباط العريض للرحم', 'Ligamentum latum uteri', 'A10.1.02.505'],
  mesosalpinx: ['مسراق البوق', 'Mesosalpinx', 'A10.1.02.507'],
  mesovarium: ['مسراق المبيض', 'Mesovarium', 'A10.1.02.508'],
  ovary: ['المبيض', 'Ovarium', 'A09.1.01.001'],
  'abdominal ostium of uterine tube': ['الفوهة البطنية للبوق الرحمي', 'Ostium abdominale tubae uterinae', 'A09.1.02.002'],
  'body of uterus': ['جسم الرحم', 'Corpus uteri', 'A09.1.03.003'],
  'fundus of uterus': ['قاع الرحم', 'Fundus uteri', 'A09.1.03.002'],
  'uterine horns': ['قرنا الرحم', 'Cornua uteri', 'A09.1.03.004'],
  'lower uterine segment': ['القطعة السفلية من الرحم'],
  'posterior wall of uterus': ['الجدار الخلفي للرحم'],
  'anterior wall of uterus': ['الجدار الأمامي للرحم'],
  cervix: ['عنق الرحم', 'Cervix uteri', 'A09.1.03.010'],
  'internal cervical os': ['الفوهة الداخلية لعنق الرحم'],
  'external cervical os': ['الفوهة الخارجية لعنق الرحم', 'Ostium uteri', 'A09.1.03.015'],
  jejunum: ['الصائم', 'Jejunum', 'A05.6.03.001'],
  ileum: ['اللفائفي', 'Ileum', 'A05.6.04.001'],
  'terminal ileum': ['اللفائفي النهائي'],
  'hepatic flexure of colon': ['الثنية الكبدية للقولون', 'Flexura coli dextra', 'A05.7.03.003'],
  'transverse colon': ['القولون المستعرض', 'Colon transversum', 'A05.7.03.004'],
  'ascending colon': ['القولون الصاعد', 'Colon ascendens', 'A05.7.03.002'],
  'vermiform appendix': ['الزائدة الدودية', 'Appendix vermiformis', 'A05.7.02.007'],
  'descending colon': ['القولون النازل', 'Colon descendens', 'A05.7.03.006'],
  'ileocecal valve': ['الصمام اللفائفي الأعوري'],
  cecum: ['الأعور', 'Caecum', 'A05.7.02.001'],
  rectum: ['المستقيم', 'Rectum', 'A05.7.04.001'],
  'sigmoid colon': ['القولون السيني', 'Colon sigmoideum', 'A05.7.03.007'],
  'splenic flexure of colon': ['الثنية الطحالية للقولون', 'Flexura coli sinistra', 'A05.7.03.005'],
  ureter: ['الحالب', 'Ureter', 'A08.2.01.001'],
  'dome of urinary bladder': ['قبة المثانة البولية'],
  'smooth muscle of bladder neck': ['العضلات الملساء لعنق المثانة'],
  'base of urinary bladder': ['قاعدة المثانة البولية', 'Fundus vesicae', 'A08.3.01.004'],
  'trigone of urinary bladder': ['مثلث المثانة البولية', 'Trigonum vesicae', 'A08.3.01.024'],
  'ureteral orifice': ['فوهة الحالب', 'Ostium ureteris', 'A08.3.01.026'],
  'uterine artery': ['الشريان الرحمي', 'Arteria uterina', 'A12.2.15.029'],
  'uterine vein': ['الوريد الرحمي', 'Vena uterina', 'A12.3.10.015'],
};

export function referenceTerm(name: string): Entry | undefined {
  const key = name.toLowerCase().replace(/_/g,' ').replace(/^vh f /,'')
    .replace(/\b(?:left|right)\b/g,'').replace(/\s+/g,' ').trim();
  return Object.prototype.hasOwnProperty.call(terms, key) ? terms[key] : undefined;
}

// Regional context only. A wall, opening or ligament must not inherit the
// function, vascular supply or clinical advice of a different search hit.
const context: [RegExp, string, string, string][] = [
  [/mammary|nipple|areola|lactiferous|of breast/, 'Thorax', 'Glandular tissue and fat lie superficial to the pectoral fascia. Lactiferous ducts open at the nipple.', 'تقع الأنسجة الغدية والدهون أمام اللفافة الصدرية، وتفتح القنوات اللبنية عند الحلمة.'],
  [/^(ilium|pubis|ischium) (compact|spongy) bone/, 'Pelvis', 'The ilium, ischium and pubis form the hip bone. The model separates compact and spongy bone.', 'تشكّل الحرقفة والإسك والعانة عظم الورك. يعرض النموذج العظم الكثيف والإسفنجي بشكل منفصل.'],
  [/body of uterus/, 'Pelvis', 'The uterine body lies between the fundus and the isthmus. The bladder lies anterior to the uterus and the rectum posterior to it.', 'يقع جسم الرحم بين القاع والبرزخ. تقع المثانة أمام الرحم والمستقيم خلفه.'],
  [/uterine artery/, 'Pelvis', 'The uterine artery supplies the uterus and passes above the ureter near the cervix.', 'يغذي الشريان الرحمي الرحم ويمر فوق الحالب بالقرب من عنق الرحم.'],
  [/uterine vein/, 'Pelvis', 'The uterine venous plexus drains through uterine veins into the internal iliac veins.', 'تصرّف الأوردة الرحمية الدم من الضفيرة الوريدية الرحمية إلى الأوردة الحرقفية الداخلية.'],
  [/vagina|cervix|cervical os/, 'Pelvis and Perineum', 'The cervix projects into the upper vagina. Its canal opens into the vagina through the external os.', 'يبرز عنق الرحم في الجزء العلوي من المهبل، وتتصل قناته بالمهبل عبر الفوهة الخارجية.'],
  [/ligament|mesovarium|mesosalpinx/, 'Pelvis', 'The broad ligament is a fold of peritoneum. Its mesosalpinx is related to the uterine tube and its mesovarium attaches to the ovary.', 'الرباط العريض طية صفاقية. يرتبط مسراق البوق بالبوق الرحمي ويتصل مسراق المبيض بالمبيض.'],
  [/uterine tube/, 'Pelvis', 'The uterine tube extends from the uterus towards the ovary. The fimbriae border its abdominal opening.', 'يمتد البوق الرحمي من الرحم باتجاه المبيض وتحيط الخملات بفتحته البطنية.'],
  [/ovary/, 'Pelvis', 'The ovaries produce oocytes and secrete reproductive hormones.', 'ينتج المبيضان البويضات ويفرزان هرمونات تناسلية.'],
  [/uterus|uterine/, 'Pelvis', 'The fundus is the rounded upper part of the uterus. The body continues inferiorly toward the cervix.', 'القاع هو الجزء العلوي المستدير من الرحم ويمتد الجسم إلى أسفل باتجاه عنق الرحم.'],
  [/bladder|ureter/, 'Abdomen and Pelvis', 'The ureters carry urine from the renal pelves into the urinary bladder. Their openings form two corners of the bladder trigone.', 'ينقل الحالبان البول من حويضتي الكليتين إلى المثانة وتشكل فوهتاهما زاويتين من مثلث المثانة.'],
  [/rectum|sigmoid/, 'Pelvis', 'The rectum continues from the sigmoid colon to the anal canal and stores stool before defecation.', 'يمتد المستقيم من القولون السيني إلى القناة الشرجية ويخزن البراز مؤقتًا قبل التبرز.'],
  [/ileum|cecum|ileocecal|appendix/, 'Abdomen', 'The terminal ileum opens into the cecum, the first part of the large intestine. The appendix arises from the cecum.', 'يفتح اللفائفي النهائي في الأعور، وهو أول أجزاء الأمعاء الغليظة، ومنه تنشأ الزائدة الدودية.'],
  [/jejunum/, 'Abdomen', 'The jejunum is the segment of small intestine between the duodenum and ileum. It absorbs nutrients.', 'يقع الصائم بين الاثني عشر واللفائفي وهو جزء من الأمعاء الدقيقة يمتص المغذيات.'],
  [/colon/, 'Abdomen', 'The ascending, transverse, descending and sigmoid colon conduct intestinal contents toward the rectum and absorb water and electrolytes.', 'ينقل القولون الصاعد ثم المستعرض فالنازل فالسيني المحتويات نحو المستقيم ويمتص الماء والأملاح.'],
];

export function referenceContext(name: string) {
  const hit = context.find(([pattern]) => pattern.test(name.toLowerCase()));
  return hit && { region: hit[1], en: hit[2], ar: hit[3] };
}
