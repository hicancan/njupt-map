// Offsets and lengths address the wire pack. NJTS exists only after inflation.
export const FULL_PACK_LIMIT = 32 * 1024 * 1024;

export function packSpans(manifest) {
  if (manifest?.format !== 'njupt-twin/2' || manifest.pack !== 'twin.pack' || !Array.isArray(manifest.chunks)) {
    throw Error('不支持的校园模型格式，需使用 njupt-twin/2');
  }
  let end = 0;
  const spans = [manifest.eager, manifest.palette, ...manifest.chunks].map(s => {
    if (s?.offset !== end || !Number.isSafeInteger(s.length) || s.length < 2
        || s.length > FULL_PACK_LIMIT || !Number.isSafeInteger(s.raw_length) || s.raw_length < 32
        || s.raw_length > FULL_PACK_LIMIT || !Number.isSafeInteger(end + s.length)) {
      throw Error('模型分段不完整或超出安全大小');
    }
    end += s.length;
    return [s.offset, {length:s.length, rawLength:s.raw_length}];
  });
  return {size: end, spans: new Map(spans)};
}

async function exactBytes(stream, size, label) {
  if (!stream) throw Error(label+'为空');
  const reader = stream.getReader(), bytes = new Uint8Array(size);
  let n = 0;
  try {
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      if (value.length > size - n) {
        await reader.cancel().catch(() => {});
        throw Error(label+'超过清单大小');
      }
      bytes.set(value, n);
      n += value.length;
    }
  } finally { reader.releaseLock(); }
  if (n !== size) throw Error(label+'不完整');
  return bytes;
}

async function exactBody(response, size) {
  const length = response.headers.get('Content-Length');
  const encoding = response.headers.get('Content-Encoding') || 'identity';
  if (encoding.toLowerCase() !== 'identity' || (length !== null && !/^\d+$/.test(length))
      || (length !== null && Number(length) !== size)) {
    await response.body?.cancel();
    throw Error('模型响应长度与清单不符或被 HTTP 再压缩');
  }
  return exactBytes(response.body,size,'模型下载');
}

function inflater() {
  try { return new DecompressionStream('deflate-raw'); }
  catch (cause) { throw Error('此浏览器不支持 deflate-raw 校园模型，请更新浏览器',{cause}); }
}

async function inflate(decoder, bytes, size, offset) {
  const source = new ReadableStream({start(stream) { stream.enqueue(bytes); stream.close(); }});
  try {
    const decoded = await exactBytes(source.pipeThrough(decoder), size, '解压后模型分段');
    if (decoded[0] !== 78 || decoded[1] !== 74 || decoded[2] !== 84 || decoded[3] !== 83)
      throw Error('缺少 NJTS 段头');
    return decoded;
  } catch (cause) {
    throw Error(`模型分段解压失败（${offset}）：${cause.message || cause}`,{cause});
  }
}

/**
 * Fetch the exact single range. A static host that ignores Range may serve a
 * bounded copy of this same pack; its sections still use the one decoder.
 */
export function packReader(url, manifest, {fetcher = fetch, onBody = () => {}, requireRange = false} = {}) {
  const {size, spans} = packSpans(manifest);
  let full, pending = Promise.resolve();
  async function next({offset, length, raw_length}) {
    const span = spans.get(offset);
    if (!span || span.length !== length || span.rawLength !== raw_length) throw Error('未知的模型分段');
    const decoder = inflater();
    const end = offset + length - 1;
    if (full) return inflate(decoder,full.subarray(offset,end+1),raw_length,offset);
    const response = await fetcher(url, {headers: {Range: `bytes=${offset}-${end}`}});
    if (!requireRange && response.status === 200 && !response.headers.has('Content-Range')) {
      if (size > FULL_PACK_LIMIT) {
        await response.body?.cancel();
        throw Error('该主机不支持 Range；模型超过 32 MiB，需换用支持 Range 的主机');
      }
      full = await exactBody(response, size);
      onBody({mode: 'full', bytes: size, requested: [offset, end]});
      return inflate(decoder,full.subarray(offset,end+1),raw_length,offset);
    }
    const range = response.headers.get('Content-Range')?.match(/^bytes (\d+)-(\d+)\/(\d+)$/i);
    if (response.status !== 206 || !range || +range[1] !== offset || +range[2] !== end || +range[3] !== size) {
      await response.body?.cancel();
      throw Error(`模型分段响应无效（HTTP ${response.status}，${offset}–${end}）`);
    }
    const bytes = await exactBody(response, length);
    onBody({mode: 'range', bytes: length, requested: [offset, end]});
    return inflate(decoder,bytes,raw_length,offset);
  }
  return {
    read(span) {
      const result = pending.then(() => next(span));
      pending = result.catch(() => {});
      return result;
    },
  };
}
