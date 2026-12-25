# Anatomy Atlas validation scope

اجتازت الحالات الأساسية الـ67 الاختبارات البرمجية. ما زال 924 جزءًا في الأطلس المشترك من دون كود TA98 موثّق في التطبيق. العدّ يشمل تكرار التراكيب والجانبين. لا تعني الأرقام أن هناك 924 عضوًا مفقودًا. يحتاج الأطلس إلى مراجعة تشريحية متخصصة قبل أي استخدام سريري.

## Reproduce the checks

| Command | Result on this revision | What was tested |
| --- | --- | --- |
| `npm run typecheck` | Pass | TypeScript compilation |
| `npm run build` | Pass for web app | Production bundle and local models. Desktop installers, Android builds and split textbook archives were outside this run. |
| `npm run test:atlas` | Pass | Actual Draco decode of 13 files. Position and normal arrays, index bounds, face totals, component IDs, selected landmark relationships, laterality and specific terminology regressions. |
| `npm run audit:medical` | **Fails on 924 missing TA98 assignments** | Legacy mesh and profile checks, including 67 core cases with zero test failures. |

Compared to the previous source revision, 634 more shared-atlas mesh entries now resolve to TA98 codes. This is a count of resolved entries, not proof of expert validation. Class-level references for numbered vertebrae, ribs, metacarpals, metatarsals and teeth are excluded from the count of resolved individual terms.

The legacy audit reports 4,305 meshes across its existing datasets. Its exhaustive baseline checks run on Z-Anatomy. The independent female dataset has its own tests. These counts cannot be summed into a count of distinct organs.

| Z-Anatomy layer | Meshes without a TA98 assignment |
| --- | ---: |
| Skeletal | 383 |
| Muscular | 32 |
| Visceral | 69 |
| Cardiovascular | 143 |
| Nervous | 239 |
| Integumentary | 58 |
| **Total** | **924** |

Run `npm run audit:medical -- --list-gaps` for the complete JSON review list in the log. The command returns a nonzero exit status while gaps remain. The current list contains 749 distinct layer and display-name pairs, including side-specific names. Check each unresolved component against its parent anatomy and source before assigning a code. Some model subdivisions may have no direct TA98 equivalent.

## Geometry and clinical scope

- A separate lower-limb GLB has 291,390 triangles and 76 VHF components. The offline test checks both sides for each of 38 unique TA98 codes, anatomical left/right placement, Arabic labels and separation from HRA components. A browser smoke test checked donor selection, close-up navigation and switching back to the pelvis and male views.

- The six Z-Anatomy files contain 3,566,072 triangles. The six female reference files contain 2,266,133 triangles and 956 components. [Source versions and adaptation notes](FEMALE_REFERENCE.md) explain the different coordinate frames.
- The female checks compare ovarian and gland laterality, vertical ordering of fundus, cervix and vagina, and anteroposterior ordering of selected bladder, vaginal and rectal components. These are sampled relationships, not a full collision analysis.
- The shared female overlay is approximate. Generated landmarks are estimates. Color, opacity and smoothing are display choices. A missing code is shown as unverified. The software does not establish clinical accuracy, normal variation, surgical margins or patient-specific coordinates.
- Regression cases distinguish popliteus, adductor brevis, gluteus minimus and coracobrachialis, the two heads of biceps femoris, and corresponding phalanges in the hand and foot. The audit accepts the actual TA98 codes for skin, scalp hair and pubic hair.

## Selected references

- [Female pelvic cavity](https://www.ncbi.nlm.nih.gov/books/NBK538435/), [bladder](https://www.ncbi.nlm.nih.gov/books/NBK531465/) and [breast](https://www.ncbi.nlm.nih.gov/books/NBK519575/).
- [Biceps femoris](https://www.ncbi.nlm.nih.gov/books/NBK546688/), [gastrocnemius](https://www.ncbi.nlm.nih.gov/books/NBK532946/) and [gastrocnemius venous anatomy](https://pubmed.ncbi.nlm.nih.gov/16359881/).
- [Tibial vascular anatomy](https://pmc.ncbi.nlm.nih.gov/articles/PMC7230153/), [bone circulation](https://pubmed.ncbi.nlm.nih.gov/3365898/) and [skeletal innervation](https://pmc.ncbi.nlm.nih.gov/articles/PMC6533434/).
- [TA98 hand phalanges](https://ifaa.unifr.ch/Public/EntryPage/TA98%20Tree/TA98%20EN/02.4.10%20TA98%20EN.htm) and [TA98 foot phalanges](https://ifaa.unifr.ch/Public/EntryPage/TA98%20Tree/TA98%20EN/02.5.18%20TA98%20EN.htm).
