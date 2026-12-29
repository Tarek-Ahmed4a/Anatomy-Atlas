> For the current female reconstruction, see [Preview 1](FEMALE_PREVIEW.md). The instructions below describe the earlier branch.

# Free atlas preview

نسخة تجريبية على فرع منفصل. روابط التحميل في صفحة الإصدارات تخص النسخة المنشورة. لتجربة التعديلات شغّل الفرع محليًا.

```sh
git clone --branch atlas/free-preview --single-branch https://github.com/Tarek-Ahmed4a/Anatomy-Atlas.git atlas-preview
cd atlas-preview
npm ci
npm run audit:medical
npm run dev
```

## Review in the existing 3D Master Atlas

1. اختر Female وفعّل Visceral. أخفِ العضلات والعظام عند الحاجة. ابحث عن Vagina وCervix وRectum وCecum وIleum. جرّب العزل والرجوع لكل عضو.
2. فعّل Cardiovascular وابحث عن Left uterine artery وRight uterine artery. مواضع تقاطع الحالب مع الشريان تقريبية على الشريان. لا تستخدمها لتخطيط جراحة.
3. فعّل Integumentary وLandmarks لمراجعة نقطة ماكبيرني على جدار البطن. قد يختلف موضع قاعدة الزائدة.
4. جرّب Male ثم Female. راجع اختفاء الأعضاء الخاصة بكل نموذج عند التبديل. قارن اسم Adductor brevis وكوده على الناحيتين.
5. راجع الحوض من الجانب ومع القطع السهمي. افحص الوصلات عند الكليتين والأمعاء والعلاقة بين الأعضاء والهيكل قبل أي دمج.

## Scope

The two local female files supply 58 visceral components and four vessels. Some components are parts of the same organ. The viewer mounts them through the existing visceral and cardiovascular layers and removes the corresponding overlapping Z meshes in the female view. The two mammary files still use the existing overlay. The original individual organ files remain available to the NIH explorer.

This is a hybrid educational model. Skeletal proportions, external surface, most muscles and many vessels are still shared with the original atlas. The female urethra and external genitalia have no dedicated replacement here. No new male visceral meshes are included. The relative position of the uterus, bladder and rectum uses a shared frame. The transform to the other donor is approximate. Tissue intersections, partial vessels, transitions to the upper digestive tract and connections at the renal pelves still require expert review. The landmark markers are estimates. McBurney’s point uses the right lower abdominal surface. The ureter markers use the nearby uterine artery on each side and do not measure a surgical distance.

The automated checks cover identifiers, left and right names, sex filtering, asset decoding and basic spatial relationships. A pending TA98 code is an unresolved mapping. A mesh count is not a count of anatomical entities. Neither a successful build nor passing these tests establishes clinical accuracy.

## Data and changes

- Kristen Browne and Heidi Schlehlein, HuBMAP Human Reference Atlas, [3D Reference Organ Set for Female](https://lod.humanatlas.io/ref-organ/united-female/v1.10), [reference library](https://humanatlas.io/3d-reference-library), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Based on the [NLM Visible Human Project](https://www.nlm.nih.gov/research/visible/visible_human.html). Prepared geometry and credits from [slorksmo/Human-Atlas](https://github.com/slorksmo/Human-Atlas/blob/5bb5713aab18d7fe9380c3339eb09f173491ea06/public/ATTRIBUTION.md).
- To rebuild, pass the [two input GLBs in their original directory](https://github.com/Tarek-Ahmed4a/Anatomy-Atlas/tree/856153bf30df5992b0c0c8310a9edae2b926d930/public/models/hra-female) to `node scripts/packPelvicReference.mjs /path/to/hra-female`. It selects components, standardizes names, corrects reversed round ligament laterality by geometry, scales and rotates the group, blends the upper ureters toward the renal pelves and repacks with Draco. HRAF IDs refer to this conversion only.
- [Z-Anatomy](https://www.z-anatomy.com/), Gauthier Kervyn and contributors, derived from BodyParts3D, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The six adapted GLBs retain this license. Compatible coincident normals were averaged per primitive and the geometry recompressed. To reproduce, run `node scripts/smoothAtlas.mjs /path/to/zanatomy` with the unmodified folder from 8c0cfb6857983ed9bf29b098ffdf75cc01e64619.
- [IFAA TA98](https://ifaa.unifr.ch/Public/EntryPage/HomePublic.html) chapters 4, 5, 8, 9, 10, 12 and 16 inform the specific identities. The project’s existing [atlasTerms and qualifiedTerms lookup tables](https://github.com/Tarek-Ahmed4a/Anatomy-Atlas/tree/6fbfee80bcfc3ef9e00f284e656c688f20ac65f8/src/data) use the [terminology export](https://github.com/mhalle/taviewer/blob/master/src/human.json) and [database notice](https://github.com/mhalle/ta98-sqlite/blob/master/LICENSE).
- [Uterus and adjacent organs](https://www.ncbi.nlm.nih.gov/books/NBK470297/), [retroperitoneal anatomy](https://pmc.ncbi.nlm.nih.gov/articles/PMC6334244/), [variability of the appendiceal base](https://pubmed.ncbi.nlm.nih.gov/8435952/).

### Database notice

```text
The code for parsing the TA web site and the databases created are licensed
under the MIT License.  The TA itself is not under a clear license.  We are
working to establish the exact terms of the TA license and will comply with it.

MIT License

Copyright (c) 2017

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
