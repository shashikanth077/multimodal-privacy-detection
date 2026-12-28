// Copy dist/index.html into one folder per app route (dist/how/index.html, …).
// The Azure static website serves the index document of a folder, so a direct link such as
// /how answers 200 instead of falling back to the 404 document (which also shows the app,
// but with status 404). The nginx image of the offline demo uses try_files and does not need it.
// The list must match src/app/router.tsx (a unit test checks it).
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const ROUTES = [
  "report",
  "checks",
  "how",
  "research",
  "research/evaluation",
  "research/datasets",
  "research/policy",
  "research/check",
  "research/results",
  "research/settings",
];

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const dist = join(dirname(fileURLToPath(import.meta.url)), "..", "dist");
  for (const r of ROUTES) {
    mkdirSync(join(dist, r), { recursive: true });
    copyFileSync(join(dist, "index.html"), join(dist, r, "index.html"));
  }
  console.log(`spa-routes: index.html copied for ${ROUTES.length} routes`);
}
