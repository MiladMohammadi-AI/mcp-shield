// Renders docs/diagrams/*.mmd to docs/assets/diagrams/*.png.
//   node scripts/render_diagrams.mjs <path to mermaid.min.js>
// Get the library with `npm pack mermaid` in a temporary directory. It is not a project dependency.
import { createRequire } from "node:module";
import { mkdirSync, readdirSync, readFileSync } from "node:fs";

const { chromium } = createRequire(new URL("../frontend/package.json", import.meta.url))("@playwright/test");
const library = process.argv[2];
if (!library) throw new Error("usage: node scripts/render_diagrams.mjs <path to mermaid.min.js>");
const source = new URL("../docs/diagrams/", import.meta.url);
const target = new URL("../docs/assets/diagrams/", import.meta.url);
mkdirSync(target, { recursive: true });

const node = { primaryColor: "#16243c", primaryBorderColor: "#22c3e6", primaryTextColor: "#e8eef7" };
const theme = {
  ...node,
  background: "#101a2c",
  mainBkg: "#16243c",
  lineColor: "#7f93b2",
  textColor: "#e8eef7",
  clusterBkg: "#0c1424",
  clusterBorder: "#33507a",
  titleColor: "#9fb0c9",
  edgeLabelBackground: "#101a2c",
  actorBkg: "#16243c",
  actorBorder: "#22c3e6",
  actorTextColor: "#e8eef7",
  actorLineColor: "#33507a",
  signalColor: "#9fb0c9",
  signalTextColor: "#e8eef7",
  noteBkgColor: "#1d3354",
  noteBorderColor: "#3b82f6",
  noteTextColor: "#e8eef7",
  fontFamily: "Segoe UI, Inter, sans-serif",
  fontSize: "17px",
};

const browser = await chromium.launch();
for (const file of readdirSync(source).filter((name) => name.endsWith(".mmd"))) {
  const page = await browser.newPage({ viewport: { width: 1600, height: 1200 }, deviceScaleFactor: 2 });
  await page.setContent(`<body style="margin:0;background:#101a2c"><div id="d" style="display:inline-block;padding:32px"></div>`);
  await page.addScriptTag({ path: library });
  await page.evaluate(
    async ([code, themeVariables]) => {
      window.mermaid.initialize({ startOnLoad: false, theme: "base", themeVariables, flowchart: { useMaxWidth: false }, sequence: { useMaxWidth: false } });
      const { svg } = await window.mermaid.render("g", code);
      document.getElementById("d").innerHTML = svg;
    },
    [readFileSync(new URL(file, source), "utf-8"), theme],
  );
  const name = file.replace(".mmd", ".png");
  await page.locator("#d").screenshot({ path: new URL(name, target).pathname.replace(/^\/([A-Z]:)/, "$1") });
  await page.close();
  console.log(name);
}
await browser.close();
