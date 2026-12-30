import react from '@vitejs/plugin-react'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { defineConfig } from 'vite'

// En développement, l'interface parle au service déjà lancé, avec sa clé.
function service() {
  try {
    const dossier = process.env.TIROIR_DONNEES ?? join(process.env.LOCALAPPDATA ?? '', 'Tiroir')
    return JSON.parse(readFileSync(join(dossier, 'service.json'), 'utf8')) as { port: number; cle: string }
  } catch {
    return null
  }
}

export default defineConfig(({ command }) => {
  const s = command === 'serve' ? service() : null
  return {
    plugins: [react()],
    build: { outDir: '../tiroir/web', emptyOutDir: true, assetsInlineLimit: 0 },
    server: s
      ? {
          proxy: {
            '/api': {
              target: `http://127.0.0.1:${s.port}`,
              headers: { 'X-Tiroir-Cle': s.cle, Origin: `http://127.0.0.1:${s.port}` },
              changeOrigin: true,
            },
          },
        }
      : undefined,
  }
})
