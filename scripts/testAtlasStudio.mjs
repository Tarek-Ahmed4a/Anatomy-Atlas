// Run with npm run test:atlas. Offline, using actual production modules and GLB streams.
import { build } from 'esbuild';
import { createRequire } from 'node:module';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import draco3d from 'draco3d';
const tmp = fs.mkdtempSync('.audit-studio-');
try {
  await build({
    stdin: {
      contents: `
    export * from './src/utils/anatomyParser';
    export * from './src/data/clinicalBaseline';
    export * from './src/utils/femaleReference';
    export * from './src/services/medicalKnowledgeService';
    export * from './src/data/termLookup';`,
      resolveDir: process.cwd(),
    },
    bundle: true,
    platform: 'node',
    format: 'cjs',
    outfile: tmp + '/test.cjs',
  });
  const api = createRequire(process.cwd() + '/package.json')(
    './' + tmp + '/test.cjs'
  );
  const names = [
    ['Adductor_brevis', 'A04.7.02.027', 'المقربة القصيرة', 'Obturator'],
    ['Popliteus_muscle', 'A04.7.02.050', 'المأبضية', 'Tibial'],
    [
      'Gluteus_minimus_muscle',
      'A04.7.02.008',
      'الألوية الصغرى',
      'Superior gluteal',
    ],
    [
      'Coracobrachialis_muscle',
      'A04.6.02.017',
      'الغرابية العضدية',
      'Musculocutaneous',
    ],
  ];
  const io = new NodeIO()
    .registerExtensions(ALL_EXTENSIONS)
    .registerDependencies({
      'draco3d.decoder': await draco3d.createDecoderModule(),
    });
  const legPath = 'public' + api.legLayer.localPath;
  const legs = (await io.read(legPath)).getRoot().listNodes();
  assert.equal(legs.length, 76);
  assert.equal(fs.statSync(legPath).size, api.legLayer.sizeBytes);
  const pairs = new Map();
  let limbTriangles = 0;
  for (const node of legs) {
    const { hraId, hraLabel, hraSystem } = node.getExtras();
    assert.equal(hraSystem, 'donor-muscle');
    assert(
      api.includeFemalePart(hraId, 'legs') &&
        !api.includeFemalePart(hraId, 'body')
    );
    assert(!api.includeFemalePart('HRAF0008', 'legs'));
    const primitive = node.getMesh().listPrimitives()[0];
    const pos = primitive.getAttribute('POSITION');
    assert(pos.getArray().every(Number.isFinite));
    assert(primitive.getAttribute('NORMAL').getArray().every(Number.isFinite));
    assert(
      primitive
        .getIndices()
        .getArray()
        .every((i) => i < pos.getCount())
    );
    limbTriangles += primitive.getIndices().getCount() / 3;
    const x = pos.getMin([])[0] + pos.getMax([])[0];
    const side = hraLabel.split(' ').at(-1);
    assert.equal(side, x > 0 ? 'Left' : 'Right', hraLabel);
    const term = api.atlasTerm(hraLabel, hraId, 'muscular');
    assert(term?.code.startsWith('A04.7.02.'), hraLabel);
    const profile = await api.fetchMedicalProfile({
      hraId,
      rawName: hraLabel,
      cleanName: hraLabel,
      system: 'muscular',
      laterality: side,
      ta98Code: term.code,
      latinName: term.latin,
    });
    assert.equal(profile.ta98Code, term.code, hraLabel);
    assert.equal(profile.cleanNameEn, hraLabel);
    assert(/[ء-ي]/.test(profile.cleanNameAr));
    if (!pairs.has(term.code)) pairs.set(term.code, new Set());
    pairs.get(term.code).add(side);
  }
  assert.equal(pairs.size, 38);
  assert([...pairs.values()].every((s) => s.size === 2));
  assert.equal(limbTriangles, api.legLayer.faceCount);
  console.log('Female lower limb checks passed', limbTriangles, 'triangles');
  const ids = new Map(),
    mus = new Set();
  let faces = 0,
    femaleFaces = 0;
  for (const layer of api.femaleLayers) {
    for (const native of [true, false]) {
      const path =
        'public/models/' +
        (native ? 'hra-female/' : 'zanatomy/') +
        layer.fileName;
      const root = (await io.read(path)).getRoot();
      let triangles = 0;
      for (const n of root.listNodes()) {
        if (!n.getMesh()) continue;
        if (!native && layer.system === 'muscular') mus.add(n.getName());
        for (const prim of n.getMesh().listPrimitives()) {
          const pos = prim.getAttribute('POSITION'),
            norm = prim.getAttribute('NORMAL');
          assert(pos.getCount() === norm.getCount() && pos.getCount() > 0);
          assert(
            pos.getArray().every(Number.isFinite) &&
              norm.getArray().every(Number.isFinite)
          );
          assert(
            prim
              .getIndices()
              .getArray()
              .every((i) => i < pos.getCount())
          );
          triangles += prim.getIndices().getCount() / 3;
        }
        if (!native) continue;
        const { hraId, hraLabel, hraSystem } = n.getExtras();
        assert(!ids.has(hraId) && /^HRAF\d{4}$/.test(hraId));
        assert(!['pregnancy', 'borrowed', 'donor-muscle'].includes(hraSystem));
        const part = {
          ...api.parseAnatomicalString(hraLabel, hraLabel, layer.system),
          hraId,
          cleanName: hraLabel,
        };
        const profile = api.resolveClinicalBaseline(part).profile;
        assert.equal(profile.cleanNameEn, hraLabel);
        if (
          hraSystem === 'reproductive' ||
          [524, 609, 610, 611, 612, 613, 614].includes(
            Number(hraId.slice(4))
          ) ||
          api.includeFemalePart(hraId, 'breast')
        ) {
          assert.equal(profile.source, 'structure-note');
          assert(/[ء-ي]/.test(profile.cleanNameAr));
        }
        const attr = n.getMesh().listPrimitives()[0].getAttribute('POSITION');
        ids.set(
          hraId,
          attr.getMin([]).map((v, i) => (v + attr.getMax([])[i]) / 2)
        );
      }
      if (native) {
        assert.equal(triangles, layer.faceCount);
        femaleFaces += triangles;
        assert.equal(fs.statSync(path).size, layer.sizeBytes);
      } else faces += triangles;
    }
  }
  assert.equal(faces, 3566072);
  assert.equal(ids.size, 956);
  assert.equal(
    [...ids.keys()].filter((id) => api.includeFemalePart(id, 'pelvis')).length,
    63
  );
  assert.equal(
    [...ids.keys()].filter((id) => api.includeFemalePart(id, 'breast')).length,
    14
  );
  assert(ids.get('HRAF0432')[0] > 0 && ids.get('HRAF0433')[0] < 0);
  assert(ids.get('HRAF0008')[0] > 0 && ids.get('HRAF0018')[0] < 0);
  assert(
    ids.get('HRAF0436')[1] > ids.get('HRAF0441')[1] &&
      ids.get('HRAF0441')[1] > ids.get('HRAF0406')[1]
  );
  assert(
    ids.get('HRAF0609')[2] > ids.get('HRAF0406')[2] &&
      ids.get('HRAF0406')[2] > ids.get('HRAF0524')[2]
  );
  for (const [name, ta, ar, nerve] of names)
    for (const side of ['Left', 'Right']) {
      const label = name + '_' + side;
      assert(mus.has(label), label);
      const part = api.parseAnatomicalString(label, undefined, 'muscular');
      assert.equal(part.ta98Code, ta);
      const p = await api.fetchMedicalProfile(part);
      assert.equal(p.ta98Code, ta);
      assert.equal(p.laterality, side);
      assert(p.cleanNameAr.includes(ar) && p.innervation.includes(nerve), name);
      if (name.startsWith('Popliteus'))
        assert(p.primaryFunctionAr.includes('الركبة'));
    }
  for (const [label, code, division] of [
    ['Short', 'A04.7.02.034', 'Common fibular'],
    ['Long', 'A04.7.02.033', 'Tibial'],
  ]) {
    const part = api.parseAnatomicalString(
      label + '_head_of_biceps_femoris_Left',
      undefined,
      'muscular'
    );
    const p = await api.fetchMedicalProfile(part);
    assert.equal(p.ta98Code, code);
    assert(p.innervation.startsWith(division));
    if (label === 'Short') assert(!p.action.includes('hip'));
  }
  for (const [area, code] of [
    ['hand', 'A02.4.10.002'],
    ['foot', 'A02.5.18.002'],
  ]) {
    assert.equal(
      api.parseAnatomicalString(
        'Proximal_phalanx_of_third_finger_of_' + area + '_Left',
        undefined,
        'skeletal'
      ).ta98Code,
      code
    );
  }
  assert.equal(api.termFamily('Vertebra T12', 'skeletal').code, 'A02.2.03.001');
  assert(!api.termFamily('Vertebra T13', 'skeletal'));
  assert(!api.atlasTerm('Vertebra T12', undefined, 'skeletal'));
  for (const [label, sys, code] of [
    ['Lunate Bone Right', 'skeletal', 'A02.4.08.005'],
    [
      'Left anterior lateral segment of liver (III)',
      'visceral',
      'A05.8.01.040',
    ],
    ['Posterior branch of obturator nerve Left', 'nervous', 'A14.2.07.016'],
    [
      'Tendon sheath of tibialis posterior muscle Right',
      'muscular',
      'A04.8.06.008',
    ],
    ['Dorsal interossei muscles of hand', 'muscular', 'A04.6.02.066'],
    ['Dorsal interossei muscles of foot', 'muscular', 'A04.7.02.070'],
  ])
    assert.equal(api.atlasTerm(label, undefined, sys)?.code, code, label);
  const unknown = api.parseAnatomicalString(
    'Unmapped_Specimen_XYZ',
    undefined,
    'skeletal'
  );
  assert.equal(api.resolveClinicalBaseline(unknown).profile.ta98Code, '');
  const bursa = api.parseAnatomicalString(
    'Trochanteric_bursa_of_gluteus_minimus_muscle_Left',
    undefined,
    'muscular'
  );
  assert.notEqual(
    api.resolveClinicalBaseline(bursa).profile.ta98Code,
    'A04.7.02.008'
  );
  console.log('Atlas checks passed', {
    faces,
    femaleFaces,
    femaleComponents: ids.size,
  });
} finally {
  fs.rmSync(tmp, { force: true, recursive: true });
}
