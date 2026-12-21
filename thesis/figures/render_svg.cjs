// Render an SVG to PNG at its own size with Playwright (run from web/, which has it).
// node ../thesis/figures/render_svg.cjs <in.svg> <out.png>
const path = require("path");
const fs = require("fs");
const { chromium } = require("playwright");
(async () => {
  const [inp, out] = process.argv.slice(2).map((p) => path.resolve(p));
  const svg = fs.readFileSync(inp, "utf8");
  const w = Number(svg.match(/width="(\d+)"/)[1]);
  const h = Number(svg.match(/height="(\d+)"/)[1]);
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  await p.goto("file://" + inp);
  await p.screenshot({ path: out });
  await b.close();
})();
