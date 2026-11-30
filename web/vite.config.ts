import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The build is written into the Python package and served by `d3argus dashboard`.
// For development, run `d3argus dashboard --port 8765 --no-browser` and `npm run dev`;
// open the Vite address with the same #token=… fragment.
const API = process.env.D3ARGUS_API ?? "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  base: "/",
  build: {
    outDir: "../src/d3argus/api/static",
    emptyOutDir: true,
    sourcemap: false,
    assetsInlineLimit: 0,
    // The wheel redistributes the bundled libraries, so their licenses ship with them.
    license: { fileName: "THIRD_PARTY_LICENSES.md" },
    chunkSizeWarningLimit: 900,
  },
  server: {
    proxy: {
      // The API only accepts its own origin, so the dev server presents itself as the API.
      "/api": { target: API, changeOrigin: true, headers: { origin: API } },
    },
  },
});
