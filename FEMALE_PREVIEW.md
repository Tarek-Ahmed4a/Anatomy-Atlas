# Female reconstruction · Preview 7

نسخة تجريبية على فرع مستقل. افتح Full Body واختر Female. جرب إخفاء الجلد أو خفض العتامة إلى 40% مع تفعيل الأنظمة الستة، وراجع الوجه والعيون والشعر والمعدة من عدة زوايا. تظل مواضع العلامات تقريبية.

## Preview 7 · Realistic PBR female skin, open 3D eyes & portrait details

- **Surface reconstruction (`public/models/female-integrated/integumentary.glb`, 2.29 MB)**: Replaced Preview 6's smoothed, closed-lid vertex-painted shell with a UV-mapped adult female **MakeHuman/MPFB2 `hm08`** (`CC0 1.0`) outer surface posed via linear-blend skinning to Z-Anatomy's anatomical standing pose, subdivided once with seam-safe UVs (`102,128` tris vs Preview 6's `879,990`), and smoothly conformed around Preview 6's internal systems while preserving all **248** named selectable anatomical surface regions with majority-vote smoothed borders.
- **PBR skin textures & optical shading**: `2048×2048` sRGB diffuse albedo (`onlytheghosts_young_eurasian_female`, scalp harmonized with `bobby_03_young_female_hairless`, both `CC0 1.0`), `1024×1024` tangent-space micro-pore normal map, and `1024×1024` anatomical roughness map (hydrated lips, matte body skin, subtle T-zone sheen, keratin nails). Upgraded in Three.js to `MeshPhysicalMaterial` (`sheen`, subtle `clearcoat`, calibrated `normalScale`).
- **Open 3D portrait details (`public/models/female-integrated/portrait_details.glb`, 1.55 MB)**:
  - Realistic open 3D eyes (inner sclera+iris geometry from MakeHuman `high-poly`, opaque outer cornea shell dropped in favor of physical `clearcoat: 1.0` studio catchlights, rich hazel-brown `brown_eye.png`, `CC0 1.0`). Auto-hides below 85% skin opacity, under X-Ray, isolate, or slicing so Z-Anatomy's real ocular structures (`Sclera`, `Cornea`, `Iris`, `Lens`, `Optic nerve`) show cleanly underneath.
  - Sculpted 3D strand eyebrows (`mindfront_eyebrows_09`, `CC0 1.0`) and eyelashes (`mindfront_eyelashes_04`, `CC0 1.0`).
  - Pulled-back brunette updo hair (`elvs_50s_updo`, `CC BY` by Elvaerwyn, with tangent-space normal map) keeping the neck, ears, clavicles, and shoulders clear for anatomical study.
  - All cosmetic portrait meshes stay non-raycastable and excluded from Omni-Search so clicking and searching remain 100% pure TA98/FMA anatomy.
- **Preview 6 bug fixes included**:
  - Removed leaked male `Meso-appendix` in `src/utils/femalePreview.ts`.
  - Preserved authored `THREE.DoubleSide` on untextured visceral meshes (fixing the `Stomach` backface hole) in `src/components/canvas/NihManifestOrgan.tsx`.
  - Softened interactive skin hover/selection emissive tint in `src/utils/clinicalReliefShader.ts` to eliminate harsh white blotches on skin regions.
  - Stripped offline-only `models/female-preview` and `models/hra-pelvis` (~2.67 MB) from production `dist/` bundles in `vite.config.ts` and `scripts/cleanMobileBuild.mjs`.
- **Additional sources & attribution**:
  - MakeHuman / MPFB2 `hm08` base mesh, macrodetails, rig/weights, anatomical UV masks, and `high-poly` eyes (`CC0 1.0`).
  - `onlytheghosts_young_eurasian_female` (`OnlyTheGhosts`, `CC0 1.0`), `bobby_03_young_female_hairless` (`bobby_03`, `CC0 1.0`), `mindfront_eyebrows_09` & `mindfront_eyelashes_04` (`Mindfront`, `CC0 1.0`).
  - `elvs_50s_updo` (`Elvaerwyn`, `CC BY`).
- **Validation status (Preview 7)**:
  - `npm run typecheck` and `npm run build` pass cleanly; `dist/models/{female-preview,hra-pelvis}` stripped.
  - `medicalProfessorAudit.mjs`, `testFreeAtlas.mjs`, and `testFit.mjs` pass (breast minimum skin margin `2.09 / 2.59 mm`, bowel vs abdominal muscle `[]`).
  - Full-body `testSurface.mjs` / `testFemalePreview.mjs` / `testSystems.mjs` have minor remaining boundary overlaps on distal toes/fingers, lateral ribs, nasal cartilage, superficial perineal branches (`Perineal_region`), and pectoral edges — tracked honestly as future refinement while visual rendering shows clean separation.

## Try the branch

```sh
git clone --single-branch --branch atlas/female-rebuild https://github.com/Tarek-Ahmed4a/Anatomy-Atlas.git atlas-female-preview
cd atlas-female-preview
npm ci
npm run audit:medical
npm run dev
```

Open the local address Vite prints in a WebGL 2 browser. The release downloads in the main README still point to the released version.

1. Select **Full Body → Female**. Leave X-Ray off, restore opacity to 100% and clear any selection. Inspect the chest, groin, wrists and eyes from several angles.
2. Toggle **Integumentary** off. With **Visceral** on, search for *Mammary adipose tissue*, *Mammary lobes* or *Main lactiferous ducts*. Peel the overlying tissue and check both sides. Use Isolate, Undo and Restore.
3. Enable **Skeletal**. Compare the compact and spongy parts of the ilium, pubis and ischium. Inspect sections through the hip joints and the relationship of bladder, uterus and rectum. Compare the pelvic and thoracic landmarks to their parent surfaces.
4. Switch to Male and back to Female. Check for stale parts, repeated organs, unexpected selections and clipping artifacts.

## Preview 6 · Female surface and neurovascular anatomy

راجع الوجه من الأمام والجانب مع عتامة الجلد 100%. جرّب البحث عن الشريان الفرجي الخارجي السطحي والأوردة الفرجية الخارجية والفرع التناسلي للعصب الفخذي التناسلي. مواضع تفرعاتها النهائية تقريبية.

The atlas still combines several sources. Preview 6 transfers facial surface relief from a separately generated adult MakeHuman reference. It leaves the original eyes, skull, dental structures, jaw and 248 named skin regions in the atlas frame. The lids are closed. The smoothing, closed lids, vertex tints and projected pigmentation are illustrative. Hands, legs and torso use the atlas surface with local corrections. Substituting the donor body wholesale would displace the fingers, knees and thoracic surface relative to the existing internal layers.

External pudendal vessels, the ilioinguinal nerve and the genital branch of the genitofemoral nerve occur in both sexes. The female display replaces the two superficial external pudendal arteries, external pudendal vein groups and genital branches with six fitted derivatives of Z-Anatomy. Separate meshes retain their parent contacts at the femoral artery, great saphenous vein and genitofemoral nerve. Distal courses are schematic. There is no segmented labial endpoint or simulated blood flow. The shared deep external pudendal arteries remain in place. References from NCBI Bookshelf cover [female external anatomy](https://www.ncbi.nlm.nih.gov/books/NBK547703/) and the [genitofemoral nerve](https://www.ncbi.nlm.nih.gov/books/NBK430733/).

The medical audit also checks skin IDs, vertex colors, crossings of the decoded surface against selected source and overlay meshes, six proximal contacts, adjacent vessels, pelvic bones and search visibility. Disjoint surfaces can still be misplaced. These geometric and software checks do not certify clinical accuracy, internal connectivity of every structure or precise landmark localization.

### Surface provenance and reproducibility

- MakeHuman Community [hm08 mesh, morph targets, rig and weights](https://github.com/makehumancommunity/makehuman/tree/a8bc2d54ff0ac92e78ff71431b1023eda42bf482/makehuman/data), [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Generated with the [Open Anatomy 3D pipeline by MervinR07](https://github.com/MervinR07/open-anatomy-3d/blob/c050aa7b1bc56ceed668199b01ea017341928d7b/pipeline/mh_female.mjs), [attribution and changes](https://github.com/MervinR07/open-anatomy-3d/blob/c050aa7b1bc56ceed668199b01ea017341928d7b/ATTRIBUTION.md), [CC BY 4.0 for their models](https://creativecommons.org/licenses/by/4.0/). Only a processed face depth template was retained. No Open Anatomy 3D internal body model was imported. Adapted atlas assets remain CC BY-SA 4.0.
- The committed template in `scripts/sculpt/relief.npz` is enough for the normal offline `npm run models:integrate` build. The viewer needs no external requests to MakeHuman or Open Anatomy 3D.
- To reproduce the template, place the files from the linked MakeHuman data revision in a temporary `mh/` folder. Copy `3dobjs/base.obj` as `makehuman_base.obj`, both `rigs/default.mhskel` and `rigs/default_weights.mhw`, and the three `targets/macrodetails/{african,asian,caucasian}-female-young.target` files. Create an `out/` directory. Run the linked script with Node and default parameters in the temporary folder. From this repository root run the following commands with the path to its result. The extractor checks the source digest.

```sh
work=$(mktemp -d)
repo=$PWD
g++ -O3 -shared -fPIC scripts/sculpt/proj.cpp -o "$work/proj.so"
(cd "$work" && python3 "$repo/scripts/sculpt/portrait.py" /path/to/out/female_skin.json "$repo/scripts/sculpt/relief.npz")
```

## Preview 5 · Surface and chest-wall reconstruction

اختار Female في Full Body. للمقارنة الجانبية فعّل العضلات والأحشاء وأخفِ الجلد، ثم أعد الجلد إلى عتامة 100% وألغِ التحديد. يمكن تحديد النسيج الضام خلف الثدي من طبقة الأحشاء والخط الأبيض من طبقة العضلات.

- The six viewer overlays live in `public/models/female-integrated`. Preview 1 is retained as build input. Preview 5 replaces the adipose envelopes with implicit surfaces fitted to the projected wall. It repositions both glands, their associated structures and branch endpoints. The paired retromammary layers and the linea alba are new educational approximations. Fat, muscle and fascia remain separate parts to support dissection.
- A common deformation moves bowel segments posterior to the sampled abdominal wall. It preserves the same IDs. No patient-specific intestinal configuration is implied. The fit check does not establish the positions of the bowel relative to every other organ.
- The skin pass welds coincident regional vertices, smooths the trunk and limbs, reshapes the chest, subdivides the surface and computes shared normals before restoring 248 region labels. The input head, hands and feet remain approximations. The model is still a hybrid.
- `npm run audit:medical` decodes both generations, samples the posterior breast and anterior wall on a common 4 mm grid per side, checks the overlay and tests bowel triangles against selected abdominal muscles. The median difference is along the anterior axis. It is specific to this model and sampling window. It does not measure normal human tissue thickness or validate all anatomical relationships.
- To regenerate these committed files, run `npm run models:integrate` from the repo root on Linux with Node, g++, Python 3, NumPy, SciPy and VTK installed. Tested with NumPy 2.3.5, SciPy 1.17.0 and VTK 9.3.1. Ordinary viewing and the JS tests need no Python. The same CC BY-SA terms described below apply to the adapted assets.
- Anatomy references include [retromammary tissue](https://www.ncbi.nlm.nih.gov/books/NBK547666/), [fascial planes](https://pmc.ncbi.nlm.nih.gov/articles/PMC5409895/) and [the rectus sheath and linea alba](https://www.ncbi.nlm.nih.gov/books/NBK537153/).

## Previous integrated preview · stages 2–4

للمراجعة افتح Full Body واختار Female. اقفل X-Ray واضبط Opacity للجلد على 100%. أخفِ الجلد وشغّل Visceral وCardiovascular وNervous. ابحث عن Ovarian vein وقارن المصب في الناحيتين. جرّب إخفاء الدهون فوق الفصوص، ثم شغّل Landmarks. راجع الحوض مع العضلات والعظام ومن الجانب، وبدّل للنموذج الذكري للتأكد من الفصل.

Preview 4 loaded the original preview skin and five compressed overlays from `public/models/female-integrated`. The remaining preview files are retained as build inputs. Run `npm run models:integrate` to regenerate the overlays, then `npm run audit:medical` and `npm run build`. No generation runs in the browser. No new dependencies, controls or paid services are required.

- **Chest and pelvis.** Sixteen blood vessel segments, four nerve branches and six illustrative lymphatic paths connect to existing structures. The four proximal uterine segments continue the four donor segments. The ovarian veins end at different vessels on the two sides. The viewer retains the relevant lymph nodes in Visceral. These curves represent selected courses, with illustrative diameters and independent selection. Contact means mesh surfaces intersect at the ends. They do not simulate a continuous lumen, flow or a complete anastomotic network.
- **Pelvic floor and urinary tract.** The overlay refits eight paired muscle and fascial components, adjusts the anterior pelvis, bladder and ureters, and supplies a schematic urethra, striated sphincter band, anal canal and puborectalis sling. The donor endpoints, shared body and newly modelled structures come from different sources. No clinical precision or exact insertion footprint is implied.
- **Appearance.** Both models use the same camera lighting and untextured tissue finishes with a separate pooled material key per finish. This keeps the original maps, vertex colours and imported GLB materials intact. No additional render pass is needed.
- **Landmarks.** Ten bilingual markers follow local mesh coordinates on the new branches. New entries are scoped to the female overlay. The existing ureter crossings remain approximate. Only the distal artery participates in those projections.
- **Review.** Test body rotation with skin opaque, then check both lateral views, an anterior cut, search, peel, undo and switching back to Male. Inspect Left ovarian vein, Right ovarian vein, Uterine artery proximal segment, Axillary mammary lymphatic pathway, Intercostal branch to areola and External urethral sphincter.

### References for the schematic paths

- [NCBI, uterine arteries](https://www.ncbi.nlm.nih.gov/books/NBK482267/), [pelvic retroperitoneal anatomy](https://pmc.ncbi.nlm.nih.gov/articles/PMC6334244/), [female internal genital anatomy](https://www.ncbi.nlm.nih.gov/books/NBK554601/).
- [Levator ani](https://www.ncbi.nlm.nih.gov/books/NBK556078/), [urethral sphincter](https://pmc.ncbi.nlm.nih.gov/articles/PMC3469827/), [anal canal](https://www.ncbi.nlm.nih.gov/books/NBK554531/). The breast references and dataset credits are below.

## Initial geometry and scope

The four compressed files in `public/models/female-preview` use the shared atlas frame. Segment numbers refer to selectable components, not counts of organs. The legacy `hra-pelvis` files are intermediate inputs. The previous free-preview notes describe that earlier build.

- The surface combines the female HRA trunk and soft tissue contours with the existing head and limb shapes and a clearance envelope around retained internal structures. A 1.25 mm sampling grid, transition smoothing and surface simplification were used offline. Sampling pitch does not measure anatomical accuracy. Regional labels projected from the previous surface are approximate. The original deep fascia and intermuscular septa remain available.
- The 16 paired breast components are derived from the female reference in a common frame. The chest wall and the envelope constrain the fit. The viewer uses its existing Visceral switch for this set, including adipose tissue. This is a display convention. Tissue within the breast is distinct from the body surface. No runtime scaling of isolated glands is needed.
- Fourteen female bony components replace the hip bones, sacrum and coccyx. The 58 prior visceral components and four uterine vessels were registered together with the pelvis, blending the offsets toward the upper urinary tract. Existing femora, most muscles, ligaments, nerves and vessels are shared. Inspect attachment sites before relying on a relationship.
- Six pelvic landmark definitions now also match the corresponding compact bone components. Surface projections and the T4 reference are approximate. The plate does not establish an individual dermatome or a surgical plane.

## Validation limits

`npm run audit:medical` checks the scene composition, several bilateral labels, visibility flags, selected organ positions and unique landmark IDs. The preview test decodes Draco geometry, applies node transforms and checks triangle intersections between pectoralis major and the 16 breast components, and between skin and the specific structures listed in the test. The systems test also checks 27 two-ended structures, the ureter junctions, selected bone and skin intersections and local anchor positions after compression. These tests cannot establish a patent lumen, all tissue boundaries, surface containment, clinical accuracy or the quality of interactive rendering.

This educational assembly still needs expert review. The urethra and pelvic floor are simplified. Detailed external genital structures are absent. Surface smoothing may obscure features on the face, hands and feet. No complete vascular, lymphatic or neural reconstruction is claimed. Do not use for patient-specific measurements or procedures.

## Sources and attribution

- Kristen Browne and Heidi Schlehlein, HuBMAP Human Reference Atlas, [female reference v1.10](https://lod.humanatlas.io/ref-organ/united-female/v1.10) with pubis and ischium from [v1.5](https://lod.humanatlas.io/ref-organ/united-female/v1.5), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Based on the [NLM Visible Human Project](https://www.nlm.nih.gov/research/visible/visible_human.html). Prepared by [slorksmo/Human-Atlas](https://github.com/slorksmo/Human-Atlas/blob/5bb5713aab18d7fe9380c3339eb09f173491ea06/public/ATTRIBUTION.md). [Archived input files](https://github.com/Tarek-Ahmed4a/Anatomy-Atlas/tree/856153bf30df5992b0c0c8310a9edae2b926d930/public/models/hra-female). HRAF identifiers are local to that conversion.
- Gauthier Kervyn and contributors, [Z-Anatomy](https://www.z-anatomy.com/), based on BodyParts3D, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The adapted preview GLBs are distributed under CC BY-SA 4.0. Changes include selection, registration, surface reconstruction, regional assignment, materials, normals and compression. The code license does not supersede the asset licenses.
- [Breast anatomy](https://www.ncbi.nlm.nih.gov/books/NBK519575/), [review of breast innervation](https://pubmed.ncbi.nlm.nih.gov/35652898/), [earlier source and terminology notices](FREE_PREVIEW.md#data-and-changes).
