/** Plain static hosting: no Vite middleware, SPA fallback or gzip header magic. */
import http from 'node:http';
import fs from 'node:fs/promises';
import path from 'node:path';
import { preview as vitePreview } from 'vite';
const types = {'.html':'text/html; charset=utf-8','.js':'text/javascript','.mjs':'text/javascript','.json':'application/json','.css':'text/css','.svg':'image/svg+xml','.gz':'application/gzip','.png':'image/png','.jpg':'image/jpeg'};
export async function staticServer(root = process.env.SITE_DIR || 'dist') {
  root = path.resolve(root);
  const server = http.createServer(async (req,res) => {
    try {
      const url = new URL(req.url, 'http://localhost');
      const file = path.resolve(root, '.' + decodeURIComponent(url.pathname) + (url.pathname.endsWith('/') ? 'index.html' : ''));
      if (!file.startsWith(root + path.sep)) {res.writeHead(403).end(); return;}
      const bytes = await fs.readFile(file);
      res.writeHead(200, {'Content-Type':types[path.extname(file)] || 'application/octet-stream','Content-Length':bytes.length});
      res.end(bytes);
    } catch { res.writeHead(404).end('Not found'); }
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  return { httpServer:server, close:() => new Promise(resolve => {server.closeAllConnections();server.close(resolve);}) };
}
export async function preview(options) {
  return process.argv.includes('--static') ? staticServer() : vitePreview(options);
}
