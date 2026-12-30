import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// One small script for each interactive page. The other pages have none.
export default defineConfig(({ isSsrBuild }) => ({
  plugins: [react()],
  build: isSsrBuild
    ? { copyPublicDir: false }
    : {
        manifest: true,
        modulePreload: { polyfill: false },
        rollupOptions: {
          input: [
            "src/entry/home.tsx",
            "src/entry/round.tsx",
            "src/entry/score.tsx",
            "src/entry/explore.tsx",
            "src/entry/impact.tsx",
            "src/entry/monitor.tsx",
            "src/style.css",
          ],
        },
      },
}));
