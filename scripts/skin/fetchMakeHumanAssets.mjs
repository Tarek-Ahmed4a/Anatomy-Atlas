import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

const CACHE_DIR = path.resolve('.cache/mh-female');
fs.mkdirSync(CACHE_DIR, { recursive: true });

const RAW_MPFB = 'https://raw.githubusercontent.com/makehumancommunity/mpfb2/master/src/mpfb/data';
const RAW_MH = 'https://raw.githubusercontent.com/makehumancommunity/makehuman/master/makehuman/data';

const FILES = [
  // MPFB2 base mesh, rig, weights (CC0 1.0)
  { url: `${RAW_MPFB}/3dobjs/base.obj`, out: 'mpfb/3dobjs/base.obj' },
  { url: `${RAW_MPFB}/rigs/standard/rig.default.json`, out: 'mpfb/rigs/rig.default.json' },
  { url: `${RAW_MPFB}/rigs/standard/weights.default.json`, out: 'mpfb/rigs/weights.default.json' },
  { url: `${RAW_MPFB}/targets/macrodetails/caucasian-female-young.target.gz`, out: 'mpfb/targets/caucasian-female-young.target.gz' },
  { url: `${RAW_MPFB}/targets/macrodetails/universal-female-young-averagemuscle-averageweight.target.gz`, out: 'mpfb/targets/universal-female-young-averagemuscle-averageweight.target.gz' },
  // Artist-sculpted athletic female CC0 targets (Preview 9)
  { url: `${RAW_MPFB}/targets/macrodetails/universal-female-young-maxmuscle-minweight.target.gz`, out: 'mpfb/targets/universal-female-young-maxmuscle-minweight.target.gz' },
  { url: `${RAW_MPFB}/targets/macrodetails/proportions/female-young-maxmuscle-minweight-idealproportions.target.gz`, out: 'mpfb/targets/female-young-maxmuscle-minweight-idealproportions.target.gz' },
  { url: `${RAW_MPFB}/targets/breast/female-young-maxmuscle-minweight-maxcup-maxfirmness.target.gz`, out: 'mpfb/targets/female-young-maxmuscle-minweight-maxcup-maxfirmness.target.gz' },
  { url: `${RAW_MPFB}/targets/breast/female-young-maxmuscle-minweight-averagecup-maxfirmness.target.gz`, out: 'mpfb/targets/female-young-maxmuscle-minweight-averagecup-maxfirmness.target.gz' },
  { url: `${RAW_MPFB}/targets/torso/measure-waist-circ-decr.target.gz`, out: 'mpfb/targets/measure-waist-circ-decr.target.gz' },
  { url: `${RAW_MPFB}/targets/torso/measure-hips-circ-incr.target.gz`, out: 'mpfb/targets/measure-hips-circ-incr.target.gz' },
  { url: `${RAW_MPFB}/targets/torso/measure-shoulder-dist-decr.target.gz`, out: 'mpfb/targets/measure-shoulder-dist-decr.target.gz' },
  { url: `${RAW_MPFB}/targets/stomach/stomach-tone-incr.target.gz`, out: 'mpfb/targets/stomach-tone-incr.target.gz' },
  { url: `${RAW_MPFB}/targets/pelvis/pelvis-tone-incr.target.gz`, out: 'mpfb/targets/pelvis-tone-incr.target.gz' },
  { url: `${RAW_MPFB}/targets/neck/neck-double-decr.target.gz`, out: 'mpfb/targets/neck-double-decr.target.gz' },
  { url: `${RAW_MPFB}/targets/neck/neck-scale-vert-incr.target.gz`, out: 'mpfb/targets/neck-scale-vert-incr.target.gz' },
  { url: `${RAW_MPFB}/targets/buttocks/buttocks-volume-decr.target.gz`, out: 'mpfb/targets/buttocks-volume-decr.target.gz' },
  { url: `${RAW_MPFB}/mesh_metadata/hm08_config.json`, out: 'mpfb/mesh_metadata/hm08_config.json' },
  // MPFB2 anatomical UV masks (CC0 1.0)
  { url: `${RAW_MPFB}/textures/mpfb_face.jpg`, out: 'mpfb/textures/mpfb_face.jpg' },
  { url: `${RAW_MPFB}/textures/mpfb_lips.jpg`, out: 'mpfb/textures/mpfb_lips.jpg' },
  { url: `${RAW_MPFB}/textures/mpfb_aureolae.jpg`, out: 'mpfb/textures/mpfb_aureolae.jpg' },
  { url: `${RAW_MPFB}/textures/mpfb_eyelids.jpg`, out: 'mpfb/textures/mpfb_eyelids.jpg' },
  { url: `${RAW_MPFB}/textures/mpfb_ears.jpg`, out: 'mpfb/textures/mpfb_ears.jpg' },
  { url: `${RAW_MPFB}/textures/mpfb_fingernails.jpg`, out: 'mpfb/textures/mpfb_fingernails.jpg' },
  { url: `${RAW_MPFB}/textures/mpfb_toenails.jpg`, out: 'mpfb/textures/mpfb_toenails.jpg' },
  { url: `${RAW_MPFB}/textures/mpfb_crotch.jpg`, out: 'mpfb/textures/mpfb_crotch.jpg' },
  { url: `${RAW_MPFB}/textures/mpfb_genitals.jpg`, out: 'mpfb/textures/mpfb_genitals.jpg' },
  { url: `${RAW_MPFB}/textures/sss.png`, out: 'mpfb/textures/sss.png' },
  // MakeHuman high-poly eyes (CC0 1.0)
  { url: `${RAW_MH}/eyes/high-poly/high-poly.obj`, out: 'mh/eyes/high-poly/high-poly.obj' },
  { url: `${RAW_MH}/eyes/high-poly/high-poly.mhclo`, out: 'mh/eyes/high-poly/high-poly.mhclo' },
  { url: `${RAW_MH}/eyes/materials/brown_eye.png`, out: 'mh/eyes/materials/brown_eye.png' },
  // Official MakeHuman community asset packs
  { url: 'https://files.makehumancommunity.org/asset_packs/skins01/skins01_cc0.zip', out: 'packs/skins01_cc0.zip' },
  { url: 'https://files.makehumancommunity.org/asset_packs/eyebrows01/eyebrows01_cc0.zip', out: 'packs/eyebrows01_cc0.zip' },
  { url: 'https://files.makehumancommunity.org/asset_packs/eyelashes01/eyelashes01_cc0.zip', out: 'packs/eyelashes01_cc0.zip' },
  { url: 'https://files.makehumancommunity.org/asset_packs/hair02/hair02_ccby.zip', out: 'packs/hair02_ccby.zip' },
];

function download(url, outRel) {
  const dest = path.join(CACHE_DIR, outRel);
  if (fs.existsSync(dest) && fs.statSync(dest).size > 100) {
    console.log(`[SKIP] ${outRel} (${(fs.statSync(dest).size / 1024).toFixed(1)} KB)`);
    return;
  }
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  const tmp = dest + '.part';
  console.log(`[GET ] ${outRel} <- ${url}`);
  try {
    execFileSync('curl.exe', ['-4', '-fSL', '--retry', '3', '--retry-delay', '2', '--max-time', '300', '-o', tmp, url], { stdio: 'inherit' });
    fs.renameSync(tmp, dest);
    console.log(`[DONE] ${outRel} (${(fs.statSync(dest).size / 1024).toFixed(1)} KB)`);
  } catch (err) {
    if (fs.existsSync(tmp)) fs.unlinkSync(tmp);
    throw new Error(`Failed downloading ${url}: ${err.message}`);
  }
}

for (const item of FILES) {
  download(item.url, item.out);
}
console.log('All MakeHuman/MPFB2 assets fetched to .cache/mh-female');
