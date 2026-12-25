# Female anatomy in the 3D Atlas

في وضع الجسم الكامل، اختر Female ثم الحوض أو الثدي. يمكن إظهار المثانة والمستقيم وتغيير شفافية الطيات الصفاقية في الحوض. في دراسة الثدي يشير اليمين واليسار إلى جسم الشخص المعروض. استخدم زر إظهار القنوات لتقليل عتامة الفصوص والأنسجة المحيطة.

## Using the reference

In **Full body → Female**, the reference opens with four layers. Toggle other layers from the bottom bar. Search covers loaded components. Side labels refer to the subject.

| View | Content | How to explore |
| --- | --- | --- |
| Reference | 956 available meshes in six layers, 816 active initially | Enable vessels and the partial muscle set as needed. |
| Pelvis | 63 components including reproductive structures, selected vessels, bones, rectum and bladder components | Rotate laterally to compare depth. Toggle folds, bladder and rectum between faint and solid. Bones and vessels can be switched off. |
| Breast | 14 components across two sides | Use Right or Left to frame a gland. Reveal ducts reduces the opacity of overlapping tissues. Both restores the study. |
| Legs | 76 lower-limb muscles or separate heads, 38 pairs | Study the hip, knee or calf. This study uses a different female donor. |
| Shared | Z-Anatomy plus the older supplemental overlay | Explore broader muscle and skeleton coverage. The female alignment in this view is approximate. |

These are educational assemblies. A component can be one part of an organ, a vessel segment or a group of structures. The reference has **partial skeleton and muscle coverage**. Its body surface, colored tissues and cutaways illustrate relationships. They do not establish dimensions for a particular patient. Pregnancy components are excluded. A clipping plane does not reconstruct a histological or radiological section.

## Source and changes

- Kristen Browne and Heidi Schlehlein, HuBMAP Human Reference Atlas, *3D Reference Organ Set for Female*, 2023–2026. [Reference library](https://humanatlas.io/3d-reference-library) · [v1.10](https://lod.humanatlas.io/ref-organ/united-female/v1.10) · [v1.5](https://lod.humanatlas.io/ref-organ/united-female/v1.5) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Based on the [NLM Visible Human Project](https://www.nlm.nih.gov/research/visible/visible_human.html), Spitzer and Whitlock.
- We used the [prepared geometry and attribution](https://github.com/slorksmo/Human-Atlas/blob/5bb5713aab18d7fe9380c3339eb09f173491ea06/public/ATTRIBUTION.md) from slorksmo/Human-Atlas. Its female assembly includes eight parts of the ischium and pubis from v1.5, simplified geometry, normalized coordinates and quantized normals. Only its HRAF0000–HRAF0963 series is used here, excluding HRAF0398–HRAF0405. No supplemental donor muscle or borrowed male meshes are included in the reference. HRAF numbers identify parts in this conversion only.
- This adaptation groups parts into layers, preserves their relative placement, applies an illustrative palette and packs Draco-compressed GLBs with searchable metadata. Repacking checks source indices, triangle counts and per-mesh bounds. The tolerance of 0.1 mm for bounds measures conversion drift from the prepared input only.
- The separate [Z-Anatomy](https://www.z-anatomy.com/) layers by Gauthier Kervyn and contributors retain their [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) license. We smoothed compatible surface normals within each primitive and re-encoded the meshes with quantization. The lighting and surface finish do not add scanned tissue detail.

## Lower-limb study

Thor E. Andreassen, Donald R. Hume, Landon D. Hamilton, Karen E. Walker, Sean E. Higinbotham and Kevin B. Shelburne. [Three Dimensional Lower Extremity Musculoskeletal Geometry of the Visible Human Female and Male](https://doi.org/10.1038/s41597-022-01905-2), Scientific Data 10, 34 (2023). [University of Denver dataset](https://digitalcommons.du.edu/visiblehuman/1/) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Source imagery from the NLM Visible Human Project.

The [prepared adaptation](https://github.com/slorksmo/Human-Atlas/blob/5bb5713aab18d7fe9380c3339eb09f173491ea06/public/ATTRIBUTION.md) converted units, fitted groups to reference bones, simplified geometry and derived normals. The source reports 17–36 mm differences between corresponding bones. This version displays only VHF0000–VHF0075 in a separate scene, without HRA bones or organs. It normalizes muscle-head names, adds bilateral labels and colors, and packages the data as a Draco GLB. Do not infer attachment coordinates across the datasets. Surface grain is a procedural shading effect, not measured histology or fiber direction.

## Rebuilding assets

The committed assets run locally. Rebuild only when maintaining the data. Install the locked dependencies first. Use the prepared public/models folder at the commit above, the original Z-Anatomy folder from this project's dd0e4b9634cd886c199a80685fba98806560d9e9 revision, and the terminology export described below.

```sh
node scripts/packFemaleReference.mjs /path/to/Human-Atlas/public/models
node scripts/packFemaleReference.mjs /path/to/Human-Atlas/public/models --legs
node scripts/smoothAtlas.mjs /path/to/original/public/models/zanatomy
node scripts/indexAtlasTerms.mjs /path/to/human.json
npm run test:atlas
```

## Terminology

The index uses individual TA98 identifiers and terms found in these models. See the [IFAA TA98 reference](https://ifaa.unifr.ch/Public/EntryPage/HomePublic.html), [terminology export](https://github.com/mhalle/taviewer/blob/master/src/human.json) with Git blob 0f5cfdc0aa768639baf2c6225941fd2cb348a510, and [database license](https://github.com/mhalle/ta98-sqlite/blob/master/LICENSE). The index excludes ambiguous labels and adds selected contextual matches in termLookup.ts and qualifiedTerms.json. For the latter, match the entire normalized name within its system. Check both the term and its parent in the export. Ambiguous names require an anatomical qualifier. Numbered structures can have a reference to a TA98 class without a unique code. An identifier is not a validation of the geometry, translation or clinical notes. See the [validation report](MEDICAL_ACCURACY_AUDIT_REPORT.md).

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
