import { defineConfig } from 'astro/config';

export default defineConfig({
  site: 'https://zeshanrajput.github.io',
  base: '/sr6-core',
  output: 'static',
  outDir: '../_site',
  trailingSlash: 'ignore',
  build: {
    format: 'file',
    assets: '_astro',
  },
});
