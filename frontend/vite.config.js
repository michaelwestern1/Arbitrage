import { defineConfig } from 'vite';
import tailwindcss from '@tailwindcss/vite';
import { fileURLToPath } from 'node:url';

// One synchronous script for the existing FastAPI page/controller.
// Bundle React rather than relying on the V68 React 16 globals.
export default defineConfig({
  plugins: [tailwindcss()],
  define: { 'process.env.NODE_ENV': JSON.stringify('production') },
  build: {
    lib: {
      entry: fileURLToPath(new URL('./src/opportunities.js', import.meta.url)),
      name: 'ArbModernResults',
      formats: ['iife'],
      fileName: () => 'opportunities.js',
    },
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
  },
});
