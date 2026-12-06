import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const isPages = process.env.GITHUB_PAGES === "true";

export default defineConfig({
  plugins: [react()],
  base: isPages ? "/YarScout/" : "/glass/",
  build: {
    outDir: isPages ? "dist" : "../webapp/glass",
    emptyOutDir: true,
  },
});
