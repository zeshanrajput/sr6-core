import { defineConfig } from 'astro/config';

export default defineConfig({
  output: 'static',
  outDir: '../_site',
  trailingSlash: 'ignore',
  build: {
    format: 'file',
    assets: '_astro',
  },
});
