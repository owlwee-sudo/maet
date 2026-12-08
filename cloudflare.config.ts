import { defineConfig } from "cf/config";

// maet is a static site: no Worker code, just the files in this folder.
// Deploy with: npx cf deploy .
export default defineConfig({
  worker: {
    name: "maet",
    compatibilityDate: "2026-12-01",
    domains: ["maet.owlwee.co"],
  },
});
