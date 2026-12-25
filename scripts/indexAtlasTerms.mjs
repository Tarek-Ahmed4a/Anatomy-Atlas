// Pass the TA98 'human.json' export documented in FEMALE_REFERENCE.md.
// Only emit terms present in our atlas. Ambiguous English labels stay unlinked.
import fs from 'node:fs';
const terms = new Map();
const normal = (s) =>
  s
    .toLowerCase()
    .replace(/[._()-]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
function visit(node) {
  const en = node.t?.en;
  for (const t of Array.isArray(en) ? en : [en]) {
    if (!t || !node.i || !node.t.la) continue;
    const key = normal(t);
    const latin = Array.isArray(node.t.la) ? node.t.la[0] : node.t.la;
    const prev = terms.get(key);
    terms.set(
      key,
      prev !== undefined && prev?.[0] !== node.i ? null : [node.i, latin]
    );
  }
  node.c?.forEach(visit);
}
visit(JSON.parse(fs.readFileSync(process.argv[2])));
const included = new Map();
for (const dir of ['zanatomy', 'hra-female']) {
  for (const file of fs
    .readdirSync('public/models/' + dir)
    .filter((n) => n.endsWith('.glb'))) {
    const data = fs.readFileSync('public/models/' + dir + '/' + file);
    const json = JSON.parse(
      data.toString('utf8', 20, 20 + data.readUInt32LE(12))
    );
    for (const node of json.nodes) {
      const label = node.extras?.hraLabel || node.name;
      if (!label) continue;
      const key = normal(label);
      const stripped = key
        .replace(/^(?:left|right) | (?:left|right)$/g, '')
        .replace(/ muscle$/, '');
      for (const k of [key, stripped]) {
        if (
          !terms.get(k) ||
          /^(?:ventricle|head|tail|body|neck|base|root|surface|apex|horn|wall|branch|cortex|nerve|artery|vein|trunk|fundus|ligament|muscle|bone|gland|skin of|duct|fat|septum|column|capsule)$/.test(
            k
          )
        )
          continue;
        included.set(k, terms.get(k));
      }
    }
  }
}
const output = [...included].sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
console.log(output.length, 'unique terms');
fs.writeFileSync(
  'src/data/atlasTerms.json',
  '{\n' +
    output
      .map(([k, v]) => '  ' + JSON.stringify(k) + ': ' + JSON.stringify(v))
      .join(',\n') +
    '\n}\n'
);
