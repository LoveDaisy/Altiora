import products from '../../research/namcha-track/products.json' with { type: 'json' };

// The reviewed product list is bundled with the app, never fetched beside the
// candidate. Verify the original response bytes before parsing or publishing it.
export async function loadParallaxMetadata({ fetcher = fetch } = {}) {
  const response = await fetcher('/namcha-track/track.json', { cache: 'no-store' });
  if (!response.ok) throw new Error(`清单 HTTP ${response.status}`);
  const bytes = await response.arrayBuffer();
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
  const hex = Array.from(digest, x => x.toString(16).padStart(2, '0')).join('');
  if (hex !== products['public/namcha-track/track.json']) {
    throw new Error('眼位清单校验失败，内容与已核验版本不一致；请重试');
  }
  return JSON.parse(new TextDecoder().decode(bytes));
}
