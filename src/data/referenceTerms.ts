// IFAA TA98 chapters 5, 8, 9, 10 and 12. Keep descriptive donor regions
// without an exact match uncoded rather than assigning the whole organ's ID.
type Entry = [arabic: string, latin?: string, code?: string];
const integratedTerms: Record<string, Entry> = {
  'uterine artery proximal segment': ['الجزء القريب من الشريان الرحمي'],
  'uterine vein proximal segment': ['الجزء القريب من الوريد الرحمي'],
  'ovarian artery': ['الشريان المبيضي', 'Arteria ovarica'],
  'ovarian vein': ['الوريد المبيضي', 'Vena ovarica'],
  'medial mammary arterial branch': ['فرع شرياني إنسي للثدي'],
  'lateral mammary arterial branch': ['فرع شرياني وحشي للثدي'],
  'medial mammary venous branch': ['فرع وريدي إنسي للثدي'],
  'lateral mammary venous branch': ['فرع وريدي وحشي للثدي'],
  'intercostal branch to areola': ['فرع للعصب الوربي إلى الهالة'],
  'axillary mammary lymphatic pathway': ['مسار التصريف اللمفي الإبطي للثدي'],
  'cervical lymphatic pathway': ['مسار التصريف اللمفي لعنق الرحم'],
  'ovarian lymphatic pathway': ['مسار التصريف اللمفي للمبيض'],
  'female urethra': ['الإحليل الأنثوي', 'Urethra feminina'],
  'external urethral sphincter': ['العضلة العاصرة الخارجية للإحليل'],
  'pudendal branch to urethral sphincter': ['فرع العصب الفرجي للعاصرة الإحليلية'],
  'anal canal': ['القناة الشرجية', 'Canalis analis'],
  'puborectalis muscle': ['العضلة العانية المستقيمية'],
  'pubococcygeus muscle': ['العضلة العانية العصعصية'],
  'iliococcygeus muscle': ['العضلة الحرقفية العصعصية'],
  'pubo analis muscle': ['العضلة العانية الشرجية'],
  'tendinous arch of levator ani': ['القوس الوتري للعضلة الرافعة للشرج'],
};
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

export function referenceTerm(name: string, rawName = name): Entry | undefined {
  const key = name.toLowerCase().replace(/_/g,' ').replace(/^vh f /,'')
    .replace(/\b(?:left|right)\b/g,'').replace(/\s+/g,' ').trim();
  if (/^vh_f_/i.test(rawName) && Object.prototype.hasOwnProperty.call(integratedTerms, key)) {
    return integratedTerms[key];
  }
  return Object.prototype.hasOwnProperty.call(terms, key) ? terms[key] : undefined;
}

// Regional context only. A wall, opening or ligament must not inherit the
// function, vascular supply or clinical advice of a different search hit.
const context: [RegExp, string, string, string][] = [
  [/mammary (arterial|venous)/, 'Thorax', 'Medial branches link to the internal thoracic vessels. Lateral branches shown here link to the lateral thoracic vessels.', 'تتصل الفروع الإنسية بالأوعية الصدرية الداخلية، والفروع الوحشية الممثلة هنا بالأوعية الصدرية الوحشية.'],
  [/axillary mammary lymphatic/, 'Thorax', 'A major route of breast lymph drainage reaches the pectoral axillary nodes. Other routes exist.', 'يصل مسار رئيسي للتصريف اللمفي للثدي إلى العقد الإبطية الصدرية، وتوجد مسارات أخرى.'],
  [/intercostal branch to areola/, 'Thorax', 'Intercostal nerve branches provide sensation to the nipple and areola. Their levels and branching vary.', 'تنقل فروع الأعصاب الوربية الإحساس من الحلمة والهالة، وتختلف مستوياتها وتفرعاتها.'],
  [/ovarian artery/, 'Abdomen and Pelvis', 'Ovarian arteries usually arise from the abdominal aorta and reach the ovaries via the suspensory ligaments.', 'تنشأ الشرايين المبيضية عادة من الأبهر البطني وتصل إلى المبيضين عبر الرباطين المعلقين.'],
  [/ovarian vein/, 'Abdomen and Pelvis', 'The right ovarian vein usually drains into the inferior vena cava and the left into the left renal vein.', 'يصب الوريد المبيضي الأيمن عادة في الوريد الأجوف السفلي والأيسر في الوريد الكلوي الأيسر.'],
  [/ovarian lymphatic/, 'Abdomen and Pelvis', 'Ovarian lymphatics accompany the ovarian vessels toward the lumbar nodes.', 'ترافق الأوعية اللمفية للمبيض الأوعية المبيضية نحو العقد القطنية.'],
  [/cervical lymphatic/, 'Pelvis', 'External iliac nodes are among several groups that receive lymph from the uterine cervix.', 'العقد الحرقفية الخارجية إحدى المجموعات التي تستقبل اللمف من عنق الرحم.'],
  [/female urethra/, 'Pelvis and Perineum', 'The female urethra leads from the bladder neck to the vestibule, anterior to the vagina.', 'يمتد الإحليل الأنثوي من عنق المثانة إلى الدهليز أمام المهبل.'],
  [/urethral sphincter/, 'Pelvis and Perineum', 'The striated urethral sphincter contributes to continence. A pudendal motor branch is represented here.', 'تساعد العاصرة الإحليلية المخططة في التحكم في البول، ويظهر هنا فرع حركي للعصب الفرجي.'],
  [/anal canal|puborectalis/, 'Pelvis and Perineum', 'The anal canal continues from the rectum. The puborectalis forms a sling around the anorectal junction and helps maintain the anorectal angle.', 'تستمر القناة الشرجية من المستقيم. تلتف العضلة العانية المستقيمية حول الوصلة الشرجية المستقيمية وتساعد في الحفاظ على زاويتها.'],
  [/pubococcygeus|pubo analis|iliococcygeus|tendinous arch of levator/, 'Pelvis', 'The levator ani and its fascial attachments support the pelvic viscera.', 'تدعم العضلة الرافعة للشرج وارتباطاتها اللفافية أحشاء الحوض.'],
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
