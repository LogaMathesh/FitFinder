import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      // The style-quiz definition is shared with the API, which validates answers against it.
      '@quiz': fileURLToPath(new URL('../api/data/style_quiz.json', import.meta.url)),
    },
  },
})
