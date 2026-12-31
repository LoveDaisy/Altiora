/** Lazy, fingerprinted surface load. Pass the existing src/namcha/model.js decode. */
export async function loadSurface(station, decode, {fetcher = fetch, signal} = {}) {
  const response = await fetcher(station.surface.url, {signal});
  if (!response.ok) throw new Error(`Surface HTTP ${response.status}`);
  const compressed = await response.arrayBuffer();
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', compressed));
  const hex = Array.from(digest, x => x.toString(16).padStart(2, '0')).join('');
  if (hex !== station.surface.sha256 || compressed.byteLength !== station.surface.bytes) {
    throw new Error(`Surface identity mismatch: ${station.id}`);
  }
  const raw = await new Response(new Blob([compressed]).stream()
    .pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
  return decode(raw);
}
