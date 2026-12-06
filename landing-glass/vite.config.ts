import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  base: "/glass/",
  build: { outDir: "../webapp/glass", emptyOutDir: true },
});
