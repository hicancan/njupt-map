import test from 'node:test';
import assert from 'node:assert/strict';
import {openRenderer} from '../web/loader.mjs';
function options({hasGpu=true,error,scene=Promise.resolve({raw:'{}',eager:new Uint8Array()})}={}) {
  const calls=[], canvas={},fresh={};
  return {calls, opts:{hasGpu,canvas,scene,replace:()=>{calls.push('replace'); return fresh;},
    load:async variant=>{calls.push(variant);return {default:async()=>{},Viewer:{create:async(v,_r,_b,gl)=>{
      calls.push(v===canvas?'original':'fresh',gl?'gl':'gpu');if(error&&!gl)throw error;
      return variant;}}};}}};
}
test('success never imports the dual variant',async()=>{
  const {calls,opts}=options();assert.equal((await openRenderer(opts)).variant,'webgpu-only');
  assert.deepEqual(calls,['webgpu-only','original','gpu']);
});
test('missing GPU imports only the dual variant',async()=>{
  const {calls,opts}=options({hasGpu:false});assert.equal((await openRenderer(opts)).variant,'dual');
  assert.deepEqual(calls,['dual','original','gl']);
});
test('a failed device retries GL on a new surface without refetching the scene',async()=>{
  const {calls,opts}=options({error:new Error('device refused')});
  await openRenderer(opts);assert.deepEqual(calls,['webgpu-only','original','gpu','replace','dual','fresh','gl']);
});
test('a failed range is not a reason to load another backend',async()=>{
  const {calls,opts}=options({scene:Promise.reject(Error('bad range'))});
  await assert.rejects(openRenderer(opts),/bad range/);assert.deepEqual(calls,['webgpu-only']);
});
