// Exercise every actual 206 from the static host against an independently decoded compiler pack.
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {once} from 'node:events';
import {readFile} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {inflateRawSync} from 'node:zlib';
import {packReader} from '../web/pack.mjs';

const [data] = process.argv.slice(2);
if (!data) throw Error('Usage: node tests/http-pack.mjs COMPILED_PACK_DIRECTORY');
const server = fileURLToPath(new URL('../serve.mjs',import.meta.url));
const host = spawn(process.execPath,[server,path.resolve(data),'0','127.0.0.1'],{stdio:['ignore','pipe','inherit']});
try {
  const [ready] = await Promise.race([
    once(host.stdout,'data'),once(host,'exit').then(()=>{throw Error('static host exited');}),
  ]);
  const port = String(ready).trim().split(/\s+/).pop();
  const url = `http://127.0.0.1:${port}/data/`;
  const response = await fetch(url+'manifest.json');
  assert.equal(response.status,200);
  const manifestBytes = new Uint8Array(await response.arrayBuffer());
  const original = await readFile(path.join(data,'manifest.json'));
  assert.deepEqual(Buffer.from(manifestBytes),original);
  const manifest = JSON.parse(new TextDecoder().decode(manifestBytes));
  const file = await readFile(path.join(data,'twin.pack'));
  const receipts = [];
  let first;
  const reader = packReader(url+manifest.pack,manifest,{requireRange:true,onBody:r=>receipts.push(r),fetcher:async (name,opts)=>{
    const reply = await fetch(name,opts);
    assert.equal(reply.status,206);
    assert.equal(reply.headers.get('Content-Encoding'),null);
    first ??= {status:reply.status,range:reply.headers.get('Content-Range'),
      bodyBytes:Number(reply.headers.get('Content-Length'))};
    return reply;
  }});
  let rawBytes = 0;
  for (const span of [manifest.eager,manifest.palette,...manifest.chunks]) {
    const decoded = await reader.read(span);
    assert.deepEqual(Buffer.from(decoded),inflateRawSync(file.subarray(span.offset,span.offset+span.length)));
    rawBytes += decoded.length;
  }
  assert.equal(receipts.length,manifest.chunks.length+2);
  assert.equal(receipts.reduce((total,r)=>total+r.bytes,0),file.length);
  assert.equal(first.bodyBytes,manifest.eager.length);
  assert.equal(first.range,`bytes 0-${manifest.eager.length-1}/${file.length}`);
  console.log(JSON.stringify({sections:receipts.length,wireBytes:file.length,rawBytes,
    firstResponse:first,decodedEagerBytes:manifest.eager.raw_length,manifestBodyBytes:manifestBytes.length,
    firstFrameSceneBodyBytes:manifestBytes.length+first.bodyBytes},null,2));
} finally { host.kill(); }
