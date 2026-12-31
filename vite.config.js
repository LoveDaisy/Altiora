import { defineConfig } from 'vite';
import { resolve } from 'node:path';
import { namchaGzipTransport } from './src/namcha/gzip-transport.mjs';

export default defineConfig({
  plugins: [namchaGzipTransport()],
  build: {
    rollupOptions: {
      input: { main: resolve(import.meta.dirname, 'index.html'), gongga: resolve(import.meta.dirname, 'gongga.html'), namcha: resolve(import.meta.dirname, 'namcha.html') },
    },
  },
});
