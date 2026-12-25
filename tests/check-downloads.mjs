// Run after building. Compare the data the UI actually receives, preserving
// array order, field order, numeric values, optional fields and empty cells.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {copies, expand, readSnapshot} from '../dist/compact.mjs';
const base = new URL('../dist/', import.meta.url);
const files = Object.entries(copies);
if (!files.length) {
  console.warn('::warning::No smaller downloads. Check the source format and size report.');
  process.exit(0);
}
for (const [source, copy] of files) {
  const bytes = readFileSync(new URL(copy, base));
  const actual = expand(JSON.parse(gunzipSync(bytes)));
  const expected = JSON.parse(readFileSync(new URL(source, base)));
  if (JSON.stringify(actual) !== JSON.stringify(expected)) throw Error('Decoded data differs for '+source);
  console.log(source, bytes.length, 'bytes, all fields match');
}
const [source, copy] = files[0];
const originalFetch = globalThis.fetch;
try {
  for (const mode of ['ok','missing','corrupt']) {
    const calls = [];
    globalThis.fetch = async url => {
      const file = url.href.slice(base.href.length);
      calls.push(file);
      if (file === copy && mode === 'missing') return new Response(null, {status:404});
      if (file === copy && mode === 'corrupt') return new Response('truncated');
      return new Response(readFileSync(url));
    };
    const result = await readSnapshot('./'+source+'?v=1');
    assert.deepEqual(calls, mode==='ok' ? [copy] : [copy,source+'?v=1']);
    if (JSON.stringify(result)!==JSON.stringify(JSON.parse(readFileSync(new URL(source,base))))) throw Error(mode);
  }
} finally { globalThis.fetch = originalFetch; }
