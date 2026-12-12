/** Read the P17 lights from its pinned sources. No browser-light changes. */
import { execFileSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { createRequire } from 'node:module';
import { readFile, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';

const runtime = fileURLToPath(new URL('../runtime/', import.meta.url));
const { build } = createRequire(resolve(runtime, 'package.json'))('esbuild');
const [repoArg, frame, out] = process.argv.slice(2);
if (!repoArg || !frame || !out) {
  throw new Error('Usage: node read_daylight.mjs STUD_REPO DAYLIGHT_RECEIPT OUT.json');
}
const repo = resolve(repoArg);
const git = (...args) => execFileSync('git', ['-C', repo, ...args], { encoding: 'utf8' }).trim();
const commit = git('rev-parse', 'HEAD');
const sources = {};
async function pinned(relative) {
  const file = resolve(repo, relative);
  assert.equal(git('rev-parse', commit + ':' + relative), git('hash-object', file),
    'P17 source must match the named revision: ' + relative);
  const data = await readFile(file);
  sources[relative] = createHash('sha256').update(data).digest('hex');
  return data.toString('utf8');
}
const harness = await pinned('scripts/world/lighting-harness.mjs');
const entry = 'src/campus/game-next/lighting.ts';
await pinned(entry);
await pinned('src/campus/game-next/sun.ts');
const match = harness.match(/moment:\s*new Date\(['"]([^'"]+)['"]\),\s*latitude:\s*([\d.-]+),\s*longitude:\s*([\d.-]+)/);
if (!match) throw new Error('Expected one fixed location and time in the P17 harness');
const options = { moment: match[1], latitude: Number(match[2]), longitude: Number(match[3]) };
const receipt = JSON.parse(await readFile(frame, 'utf8'));
assert.ok(receipt.ready && !receipt.failed && receipt.look === 'daylight');
assert.equal(new Date(options.moment).toISOString(), receipt.daylight.instant);
const result = await build({
  stdin: {
    contents: `
      import { configureDaylight } from ${JSON.stringify(resolve(repo, entry))};
      import { Scene } from 'three/webgpu';
      export function inspect({moment, latitude, longitude}) {
        const scene = new Scene(), renderer = {shadowMap: {}};
        const report = configureDaylight(scene, renderer, {moment: new Date(moment), latitude, longitude});
        const key = scene.children.filter(n => n.isDirectionalLight);
        const fill = scene.children.filter(n => n.isHemisphereLight);
        if (key.length !== 1 || fill.length !== 1) throw new Error('Unsupported lighting rig');
        const sun = key[0], dome = fill[0];
        return {
          report, exposure: renderer.toneMappingExposure,
          sun: {towards_eus: sun.position.clone().sub(sun.target.position).normalize().toArray(),
                rgb: sun.color.toArray(), intensity: sun.intensity},
          sky: {up_eus: dome.position.clone().normalize().toArray(), top: dome.color.toArray(),
                bottom: dome.groundColor.toArray(), intensity: dome.intensity},
        };
      }`,
    resolveDir: runtime,
  },
  bundle: true, format: 'esm', platform: 'node', write: false,
  nodePaths: [resolve(runtime, 'node_modules')],
});
const code = Buffer.from(result.outputFiles[0].contents).toString('base64');
const {inspect} = await import('data:text/javascript;base64,' + code);
const measured = inspect(options);
assert.equal(measured.report.instant, receipt.daylight.instant);
assert.deepEqual(measured.sky.up_eus, [0, 1, 0]);
for (const [i, value] of measured.sun.towards_eus.entries()) {
  assert.ok(Math.abs(value - receipt.daylight.lightSource.eus[i]) < 1e-8,
    'The pinned lights do not reproduce the captured key');
}
const data = {schema: 'campus-daylight/v1', commit, sources, options, ...measured};
await writeFile(out, JSON.stringify(data, null, 2) + '\n');
