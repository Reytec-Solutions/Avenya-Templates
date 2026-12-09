import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const { values } = parseArgs({
  options: {
    fieldflow: { type: "string" },
    "render-dir": { type: "string" },
    "prepare-only": { type: "boolean" },
    "update-previews": { type: "boolean" },
    "browser-path": { type: "string" },
  },
});
if (!values.fieldflow || !values["render-dir"]) {
  throw Error("Provide --fieldflow CHECKOUT and --render-dir OUTPUT from scripts/catalog.py");
}

const fieldflow = path.resolve(values.fieldflow);
const rendered = path.resolve(values["render-dir"]);
const compiler = path.join(fieldflow, "services/websites/compiler");
const read = (file) => readFileSync(file, "utf8");
const { templates } = JSON.parse(read(path.join(rendered, "catalog.json")));
const escape = (text) =>
  text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
const booking = ["html", "css"].map((ext) => {
  const name = `project-booking.${ext}`;
  const packaged = path.join(compiler, name);
  return read(existsSync(packaged) ? packaged : path.join(
    fieldflow, "apps/backend/fieldflow/frontend/src/features/websites/layout", name,
  ));
});
const head = '<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">';
const defaultCss = "*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui}img{max-width:100%}";

for (const { id, name } of templates) {
  const { project } = JSON.parse(read(path.join(rendered, id + ".json")));
  const slot = '<div data-ff-booking="true">';
  assert.equal(project.html.split(slot).length, 2, id + ": booking placeholder count");
  const mark = `${slot}<template shadowrootmode="open"><style>${booking[1]}</style>${booking[0]}</template>`;
  const html = `<!doctype html><html lang="en"><head>${head}<title>${escape(name)}</title>
<style>${defaultCss}\n${project.css}</style></head>
<body>${project.html.replace(slot, mark)}</body></html>`;
  writeFileSync(path.join(rendered, id + ".html"), html);
}
const index = `<!doctype html><html lang="en"><head>${head}<title>Studio template previews</title></head>
<body><main><h1>Studio template previews</h1><ul>${templates.map(({ id, name, industry }) =>
  `<li><a href="/${id}.html">${escape(name)}</a> · ${escape(industry)}</li>`
).join("")}</ul></main></body></html>`;
writeFileSync(path.join(rendered, "index.html"), index);

if (!values["prepare-only"]) {
  const require = createRequire(path.join(compiler, "package.json"));
  const { chromium } = require("playwright-core");
  const executablePath = values["browser-path"] || process.env.CHROMIUM_PATH;
  const browser = await chromium.launch({ executablePath, headless: true });
  const context = await browser.newContext({ reducedMotion: "reduce", serviceWorkers: "block" });
  const page = await context.newPage();
  const origin = "https://studio-catalog.example";
  const shots = path.join(rendered, "screenshots");
  mkdirSync(shots, { recursive: true });
  const sizes = [[320, 740], [390, 844], [768, 900], [1280, 900]];
  let anchors = 0;
  let disclosures = 0;
  const blocked = [];
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    const file = url.pathname;
    if (url.origin === origin && /^\/[a-z0-9-]+\.html$/.test(file))
      return route.fulfill({ path: path.join(rendered, file.slice(1)), contentType: "text/html; charset=utf-8" });
    if (url.origin === origin && /^\/media\/[a-f0-9]{64}\.webp$/.test(file))
      return route.fulfill({ path: path.join(rendered, file.slice(1)), contentType: "image/webp" });
    blocked.push(url.href);
    return route.abort();
  });
  try {
    for (const { id, name, thumbnail } of templates) {
      for (const [width, height] of sizes) {
        const label = `${id} at ${width}px`;
        const url = `${origin}/${id}.html`;
        await page.setViewportSize({ width, height });
        await page.goto(url, { waitUntil: "load" });
        await page.evaluate(() => document.fonts.ready);
        assert.equal(await page.title(), name);
        const metrics = await page.evaluate(() => {
          const image = document.querySelector(".media img");
          const booking = document.querySelector('[data-ff-booking="true"]');
          const ids = [...document.querySelectorAll("[id]")].map((element) => element.id);
          const editorIds = [...document.querySelectorAll("[data-ff-id]")].map((element) => element.dataset.ffId);
          const clippedText = [...document.querySelectorAll('h1, h2, h3, [data-ff-id="brand-name"], .book-copy a')].filter((el) => {
            const range = document.createRange();
            range.selectNodeContents(el);
            return [...range.getClientRects()].some((rect) => rect.left < -1 || rect.right > innerWidth + 1);
          }).map((el) => el.textContent);
          return {
            viewport: innerWidth,
            scrollWidth: document.documentElement.scrollWidth,
            slotCount: document.querySelectorAll('[data-ff-booking="true"]').length,
            bookingVisible: !!booking?.shadowRoot?.querySelector(".request-panel")?.offsetHeight,
            imageVisible: !!image?.naturalWidth && image.getBoundingClientRect().height > 0,
            headingCount: document.querySelectorAll("h1").length,
            uniqueIds: new Set(ids).size === ids.length && new Set(editorIds).size === editorIds.length,
            clippedText,
          };
        });
        assert.ok(metrics.scrollWidth <= metrics.viewport + 1, `${label}: page overflow ${metrics.scrollWidth}`);
        assert.equal(metrics.slotCount, 1, `${label}: booking slot`);
        assert.ok(metrics.bookingVisible, `${label}: FieldFlow preview form failed to render`);
        assert.ok(metrics.imageVisible, `${label}: hero image did not load`);
        assert.equal(metrics.headingCount, 1, `${label}: primary heading`);
        assert.ok(metrics.uniqueIds, `${label}: duplicate anchor or Studio ID`);
        assert.deepEqual(metrics.clippedText, [], `${label}: clipped heading or contact link`);

        if (width === 390 || width === 1280) {
          const localLinks = page.locator("a[href^='#']:not(.skip)");
          const linkCount = await localLinks.count();
          for (let i = 0; i < linkCount; i++) {
            const link = localLinks.nth(i);
            const href = await link.getAttribute("href");
            await link.click();
            assert.equal(new URL(page.url()).hash, href, `${label}: ${href} navigation`);
            assert.equal(await page.locator(href).count(), 1, `${label}: target for ${href}`);
            anchors++;
          }
          for (const detail of await page.locator("details").all()) {
            await detail.locator("summary").click();
            assert.equal(await detail.getAttribute("open"), "", `${label}: disclosure did not open`);
            await detail.locator("summary").click();
            assert.equal(await detail.getAttribute("open"), null, `${label}: disclosure did not close`);
            disclosures++;
          }
          await page.goto(url, { waitUntil: "load" });
          const suffix = width === 390 ? "mobile" : "desktop";
          await page.screenshot({ path: path.join(shots, `${id}-${suffix}.png`), fullPage: true });
          if (width === 1280 && values["update-previews"]) {
            await page.screenshot({
              path: path.join(shots, id + "-thumbnail.png"),
              clip: { x: 0, y: 0, width: 1280, height: 800 },
            });
          }
        }
      }
      console.log("PASS", id, "320 / 390 / 768 / 1280");
    }
    assert.deepEqual(blocked, [], "Unexpected external HTTP request");
    if (values["update-previews"]) {
      // Encode the actual browser screenshots, not the design reference artwork.
      const { spawnSync } = await import("node:child_process");
      mkdirSync(path.join(root, "previews"), { recursive: true });
      function encodePreview(source, output, options) {
        const conversion = spawnSync("cwebp", [
          "-quiet", ...options, path.join(shots, source), "-o", path.join(root, output),
        ], { stdio: "inherit" });
        assert.equal(conversion.status, 0, "cwebp failed (install WebP tools to update previews)");
      }
      for (const { id, thumbnail } of templates) {
        encodePreview(id + "-thumbnail.png", thumbnail, ["-q", "84", "-resize", "768", "480"]);
        mkdirSync(path.join(root, "previews", id), { recursive: true });
        for (const device of ["desktop", "mobile"]) {
          encodePreview(`${id}-${device}.png`, `previews/${id}/${device}.webp`, ["-q", "83"]);
        }
      }
    }
    console.log(`PASS ${templates.length * sizes.length} responsive views, ${anchors} working anchor links, ${disclosures} disclosure interactions, zero external requests`);
  } finally {
    await browser.close();
  }
}
