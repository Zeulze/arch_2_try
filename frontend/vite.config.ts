import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/users': {
        target: 'http://localhost',
        changeOrigin: true,
      },
      '/orders': {
        target: 'http://localhost',
        changeOrigin: true,
      },
      '/media': {
        target: 'http://localhost',
        changeOrigin: true,
      },
    },
  },
})
