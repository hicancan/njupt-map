/** Bundle as a relocatable static directory; do not copy the author's source tree. */
import { build } from 'esbuild';
import { copyFile, mkdir, readFile, writeFile } from 'node:fs/promises';
import { resolve, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const out = process.argv[2] ? resolve(process.argv[2]) : resolve(here, '../../build/world-three');
await mkdir(join(out, 'basis'), {recursive: true});
await build({
  absWorkingDir: here,
  entryPoints: ['main.js'],
  bundle: true,
  minify: true,
  platform: 'browser',
  format: 'esm',
  target: 'es2022',
  outfile: join(out, 'view.js'),
  legalComments: 'inline',
  plugins: [{
    name: 'single-three',
    setup(builder) {
      builder.onResolve({filter: /^three$/}, () => ({
        path: join(here, 'node_modules/three/build/three.webgpu.js'),
      }));
    },
  }],
});
await copyFile(join(here, 'index.html'), join(out, 'index.html'));
for (const file of ['basis_transcoder.js', 'basis_transcoder.wasm']) {
  await copyFile(join(here, 'node_modules/three/examples/jsm/libs/basis', file), join(out, 'basis', file));
}
const notices = await Promise.all(['three/LICENSE', 'meshoptimizer/LICENSE.md'].map(path =>
  readFile(join(here, 'node_modules', path), 'utf8')));
await writeFile(join(out, 'licenses.txt'), notices.join('\n'));
