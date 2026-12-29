# Female reconstruction · Preview 1

نسخة تجريبية على فرع مستقل. افتح Full Body واختر Female. جرّب إخفاء الجلد ثم عزل فصوص الثدي والأنسجة الدهنية، وراجع الحوض من الجانب. تظل مواضع العلامات تقريبية.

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

## Geometry and scope

The four compressed files in `public/models/female-preview` use the shared atlas frame. Segment numbers refer to selectable components, not counts of organs. The legacy `hra-pelvis` files are intermediate inputs. The previous free-preview notes describe that earlier build.

- The surface combines the female HRA trunk and soft tissue contours with the existing head and limb shapes and a clearance envelope around retained internal structures. A 1.25 mm sampling grid, transition smoothing and surface simplification were used offline. Sampling pitch does not measure anatomical accuracy. Regional labels projected from the previous surface are approximate. The original deep fascia and intermuscular septa remain available.
- The 16 paired breast components are derived from the female reference in a common frame. The chest wall and the envelope constrain the fit. The viewer uses its existing Visceral switch for this set, including adipose tissue. This is a display convention. Tissue within the breast is distinct from the body surface. No runtime scaling of isolated glands is needed.
- Fourteen female bony components replace the hip bones, sacrum and coccyx. The 58 prior visceral components and four uterine vessels were registered together with the pelvis, blending the offsets toward the upper urinary tract. Existing femora, most muscles, ligaments, nerves and vessels are shared. Inspect attachment sites before relying on a relationship.
- Six pelvic landmark definitions now also match the corresponding compact bone components. Surface projections and the T4 reference are approximate. The plate does not establish an individual dermatome or a surgical plane.

## Validation limits

`npm run audit:medical` checks the scene composition, several bilateral labels, visibility flags, selected organ positions and unique landmark IDs. The preview test decodes Draco geometry, applies node transforms and checks triangle intersections between pectoralis major and the 16 breast components, and between skin and the specific structures listed in the test. It cannot establish vessel continuity, all tissue boundaries, surface containment, clinical accuracy or the quality of interactive rendering.

This educational assembly still needs expert review. The model has no separately reconstructed female urethra or detailed external genital structures. Surface smoothing may obscure features on the face, hands and feet. No complete vascular, lymphatic or neural reconstruction is claimed. Do not use for patient-specific measurements or procedures.

## Sources and attribution

- Kristen Browne and Heidi Schlehlein, HuBMAP Human Reference Atlas, [female reference v1.10](https://lod.humanatlas.io/ref-organ/united-female/v1.10) with pubis and ischium from [v1.5](https://lod.humanatlas.io/ref-organ/united-female/v1.5), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Based on the [NLM Visible Human Project](https://www.nlm.nih.gov/research/visible/visible_human.html). Prepared by [slorksmo/Human-Atlas](https://github.com/slorksmo/Human-Atlas/blob/5bb5713aab18d7fe9380c3339eb09f173491ea06/public/ATTRIBUTION.md). [Archived input files](https://github.com/Tarek-Ahmed4a/Anatomy-Atlas/tree/856153bf30df5992b0c0c8310a9edae2b926d930/public/models/hra-female). HRAF identifiers are local to that conversion.
- Gauthier Kervyn and contributors, [Z-Anatomy](https://www.z-anatomy.com/), based on BodyParts3D, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The adapted preview GLBs are distributed under CC BY-SA 4.0. Changes include selection, registration, surface reconstruction, regional assignment, materials, normals and compression. The code license does not supersede the asset licenses.
- [Breast anatomy](https://www.ncbi.nlm.nih.gov/books/NBK519575/), [review of breast innervation](https://pubmed.ncbi.nlm.nih.gov/35652898/), [earlier source and terminology notices](FREE_PREVIEW.md#data-and-changes).
