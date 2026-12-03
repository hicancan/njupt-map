// Use decoded byte counts for validation. Encoded network sizes are reported separately.
export const FULL_PACK_LIMIT = 32 * 1024 * 1024;

export function packSpans(manifest) {
  if (manifest.format !== 'njupt-twin/1' || !Array.isArray(manifest.chunks)) {
    throw Error('不支持的校园模型格式');
  }
  let end = 0;
  const spans = [manifest.eager, manifest.palette, ...manifest.chunks].map(s => {
    if (s?.offset !== end || !Number.isSafeInteger(s.length) || s.length < 32
        || s.length > FULL_PACK_LIMIT || !Number.isSafeInteger(end + s.length)) {
      throw Error('模型分段不完整或超出安全大小');
    }
    end += s.length;
    return [s.offset, s.length];
  });
  return {size: end, spans: new Map(spans)};
}

async function exactBody(response, size) {
  const length = response.headers.get('Content-Length');
  const encoding = response.headers.get('Content-Encoding') || 'identity';
  if (length !== null && encoding === 'identity' && Number(length) !== size) {
    await response.body?.cancel();
    throw Error('模型响应长度与清单不符');
  }
  if (!response.body) throw Error('模型响应为空');
  const reader = response.body.getReader(), bytes = new Uint8Array(size);
  let n = 0;
  try {
    for (;;) {
      const {done, value} = await reader.read();
      if (done) break;
      if (value.length > size - n) {
        await reader.cancel();
        throw Error('模型响应超过清单大小');
      }
      bytes.set(value, n);
      n += value.length;
    }
  } finally { reader.releaseLock(); }
  if (n !== size) throw Error('模型下载不完整');
  return bytes;
}

/**
 * Fetch the exact single range when possible. Some static hosts ignore Range
 * and return a 200. Only accept a correctly sized complete pack and cache it
 * in this view (never make a separate full-file request or store it on disk).
 */
export function packReader(url, manifest, {fetcher = fetch, onBody = () => {}} = {}) {
  const {size, spans} = packSpans(manifest);
  let full, pending = Promise.resolve();
  async function next({offset, length}) {
    if (spans.get(offset) !== length) throw Error('未知的模型分段');
    if (full) return full.subarray(offset, offset + length);
    const end = offset + length - 1;
    const response = await fetcher(url, {headers: {Range: `bytes=${offset}-${end}`}});
    if (response.status === 200 && !response.headers.has('Content-Range')) {
      if (size > FULL_PACK_LIMIT) {
        await response.body?.cancel();
        throw Error('该主机不支持 Range；模型超过 32 MiB，需换用支持 Range 的主机');
      }
      full = await exactBody(response, size);
      onBody({mode: 'full', bytes: size, requested: [offset, end]});
      return full.subarray(offset, offset + length);
    }
    const range = response.headers.get('Content-Range')?.match(/^bytes (\d+)-(\d+)\/(\d+)$/i);
    if (response.status !== 206 || !range || +range[1] !== offset || +range[2] !== end || +range[3] !== size) {
      await response.body?.cancel();
      throw Error(`模型分段响应无效（HTTP ${response.status}，${offset}–${end}）`);
    }
    const bytes = await exactBody(response, length);
    onBody({mode: 'range', bytes: length, requested: [offset, end]});
    return bytes;
  }
  return {
    read(span) {
      const result = pending.then(() => next(span));
      pending = result.catch(() => {});
      return result;
    },
  };
}
