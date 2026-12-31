// NMC1 .gz files are downloadable gzip objects, not HTTP content-encoded NMC1.
// Sirv (used by Vite) infers Content-Encoding from the filename. Preserve the
// original compressed bytes so the canonical loadSurface can verify their SHA.
export function namchaGzipTransport() {
  const install=server=>{server.middlewares.use((request,response,next)=>{
    const pathname=new URL(request.url,'http://localhost').pathname;
    if(/^\/(?:namcha-track\/(?:s\d{2}|A_raised_to_B_eye)|namcha\/(?:max_line|max_stencil))\.bin\.gz$/.test(pathname)) {
      response.setHeader('Content-Encoding','identity');
      response.setHeader('Content-Type','application/gzip');
    }
    next();
  });};
  return {name:'namcha-gzip-objects',configureServer:install,configurePreviewServer:install};
}
