import { readFileSync } from 'node:fs'
import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'
// The .ts extension is required here: this file type-checks under
// tsconfig.node.json's nodenext resolution (allowImportingTsExtensions).
import { PRODUCT_NAME } from './src/brand.ts'

// index.html cannot import TypeScript, so the build injects the brand name
// into its %PRODUCT_NAME% placeholder. `order: 'pre'` runs before Vite's own
// env replacement, which would otherwise warn about (and leave behind) a
// placeholder it cannot resolve.
function brandTitle(): Plugin {
  return {
    name: 'brand-title',
    transformIndexHtml: {
      order: 'pre',
      handler: (html) => html.replaceAll('%PRODUCT_NAME%', PRODUCT_NAME),
    },
  }
}

// The page's colour in the default theme, dark, for the installed app's window
// and its opening screen (CK-115.1): read from the token file, because a colour
// is named there and nowhere else.
const DARK_PAGE = (() => {
  const css = readFileSync(new URL('./src/styles/tokens.css', import.meta.url), 'utf8')
  const page = /:root\[data-theme="dark"\] \{[^}]*?--pg-bg: ([^;]+);/.exec(css)?.[1]
  if (!page) throw new Error('src/styles/tokens.css: no --pg-bg in the dark block')
  return page
})()

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react(),
    brandTitle(),
    VitePWA({
      // Replace the app shell on deploy — the default strategy kept serving a
      // stale bundle across deploys (bit during CK-4 verification).
      registerType: 'autoUpdate',
      // Registration is owned by src/components/AppUpdateProvider.tsx (since
      // CK-75.1; src/components/PwaUpdatePrompt.tsx owned it from CK-8.1);
      // letting the plugin also inject its register script would register the
      // worker twice. This must be `null`, NOT the `false` the type docs call
      // equivalent: the plugin decides whether to bake skipWaiting/clientsClaim
      // into the worker via `injectRegister == null`, so `false` silently
      // builds a prompt-shaped worker that waits forever under autoUpdate.
      injectRegister: null,
      // The precache: workbox-build's default pattern, which setting this
      // replaces, kept whole, plus the self-hosted font and the sign-in
      // screen's images (CK-81), so the look works offline like the rest of
      // the app shell.
      //
      // Alerts (CK-119) are a file of ours the generated worker brings in:
      // one worker, one registration, and no change to how it is made or how
      // an update arrives. It is precached with the rest on purpose: a change
      // to it changes the worker, so a browser takes it as any update.
      workbox: {
        globPatterns: ['**/*.{js,wasm,css,html}', '**/*.{woff2,webp}'],
        importScripts: ['alerts-sw.js'],
      },
      // The icons below are read once, when a phone adds the app; they stay
      // out of the precache.
      includeManifestIcons: false,
      manifest: {
        name: PRODUCT_NAME,
        short_name: PRODUCT_NAME,
        display: 'standalone',
        theme_color: DARK_PAGE,
        background_color: DARK_PAGE,
        // The quail (CK-115.1). `maskable` is Android's, which cuts the icon
        // to its own shape: the quail inside the safe circle, on off-white.
        icons: [
          { src: '/icon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: '/icon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: '/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
    }),
  ],
})
