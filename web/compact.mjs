// Each run preserves the original field order. No empty field is inferred.
function rows(groups) {
  const result = [];
  for (const [keys, count, columns] of groups) {
    if (keys && keys.length !== columns.length) throw Error('Invalid table width');
    const start = result.length;
    for (let i = 0; i < count; i++) result.push(keys ? {} : []);
    for (let j = 0; j < columns.length; j++) {
      const [labels, values] = columns[j];
      if (values.length !== count) throw Error('Incomplete column');
      const key = keys ? keys[j] : j;
      if (key === '__proto__') throw Error('Invalid column');
      for (let i = 0; i < count; i++) {
        const value = labels ? labels[values[i]] : values[i];
        if (value === undefined) throw Error('Unknown label');
        result[start + i][key] = value;
      }
    }
  }
  return result;
}

export function expand(data) {
  data.facilities = rows(data.facilities);
  return data;
}

// Build output points only to byte-tested files in this directory. Plain
// JSON stays available for older browsers and visitors spanning a release.
export const copies = /* browser copies */ {};

export async function readSnapshot(input, options = {}) {
  const base = new URL('.', import.meta.url);
  const url = new URL(input, base);
  const copy = url.href.startsWith(base.href) && copies[url.pathname.slice(base.pathname.length)];
  if (copy && typeof DecompressionStream === 'function') {
    try {
      const response = await fetch(new URL(copy, base), options);
      if (response.ok) {
        const stream = response.body.pipeThrough(new DecompressionStream('gzip'));
        return expand(await new Response(stream).json());
      }
    } catch (error) {
      if (options.signal?.aborted) throw error;
      // A missing or truncated copy must not strand a cached app.
    }
  }
  const response = await fetch(url, options);
  if (!response.ok) throw Error('Snapshot unavailable (HTTP ' + response.status + ')');
  return response.json();
}
