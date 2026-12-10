import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const { values } = parseArgs({ options: {
  fieldflow: { type: "string" }, "render-dir": { type: "string" },
  "browser-path": { type: "string" }, "update-previews": { type: "boolean" },
} });
if (!values.fieldflow || !values["render-dir"]) throw Error("Provide --fieldflow and --render-dir from multipage.py");
const websites = path.resolve(values.fieldflow, "services/websites");
const dist = path.join(websites, "frontend/dist");
const rendered = path.resolve(values["render-dir"]);
const read = file => readFileSync(file, "utf8");
const { chromium } = createRequire(path.join(websites, "compiler/package.json"))("playwright-core");
const types = { ".css": "text/css", ".js": "application/javascript", ".webp": "image/webp", ".svg": "image/svg+xml", ".woff2": "font/woff2" };
const shots = path.join(rendered, "screenshots");
if (values["update-previews"]) mkdirSync(shots, { recursive: true });

function encode(source, destination, options = []) {
  const conversion = spawnSync("cwebp", ["-quiet", "-q", "78", ...options, source, "-o", destination], { stdio: "inherit" });
  assert.equal(conversion.status, 0, "Install cwebp to update the catalog images");
}

async function photograph(page, slug, device) {
  // The public design scrolls inside its own viewport. Expand it only for the full-length capture.
  const iframe = page.locator('iframe[title="Website design"]');
  const original = await iframe.evaluate(el => {
    const previous = el.style.height;
    const doc = el.contentDocument;
    el.style.height = doc.documentElement.scrollHeight + "px";
    return previous;
  });
  const dir = path.join(root, "previews/multipage", slug);
  mkdirSync(dir, { recursive: true });
  const raw = path.join(shots, slug + "-" + device + ".png");
  try {
    await page.screenshot({ path: raw, fullPage: true, animations: "disabled" });
    encode(raw, path.join(dir, device + ".webp"));
    if (device === "desktop") {
      const cover = path.join(shots, slug + "-cover.png");
      await page.screenshot({ path: cover, clip: { x: 0, y: 0, width: 1280, height: 800 }, animations: "disabled" });
      encode(cover, path.join(root, "previews/multipage", slug + ".webp"), ["-resize", "768", "480"]);
    }
  } finally { await iframe.evaluate((el, h) => { el.style.height = h; }, original); }
}

const browser = await chromium.launch({ executablePath: values["browser-path"], headless: true });
try {
  const catalog = JSON.parse(read(path.join(rendered, "catalog.json")));
  for (const { id } of catalog.templates) {
    const host = id + ".test";
    const origin = "https://" + host;
    const data = Object.fromEntries(["home", "services", "guide"].map(key => [key, JSON.parse(read(path.join(rendered, id, key + ".json")))]));
    const { routes, navigation } = data.home.site_design;
    const byPath = Object.fromEntries(Object.entries(routes).map(([key, route]) => [route, data[key]]));
    const errors = [];
    const context = await browser.newContext({ reducedMotion: "reduce" });
    await context.route("**/*", async route => {
      const url = new URL(route.request().url());
      const file = url.pathname;
      if (url.origin === origin) {
        if (file === "/api/site" && Object.hasOwn(byPath, url.searchParams.get("path") || "/"))
          return route.fulfill({ json: byPath[url.searchParams.get("path") || "/"] });
        if (file === "/website-design.html") return route.fulfill({ path: path.join(rendered, "website-design.html"),
          contentType: "text/html", headers: { "content-security-policy": read(path.join(rendered, "frame-policy.txt")) } });
        if (/^\/(assets|media)\/[\w.-]+$/.test(file))
          return route.fulfill({ path: path.join(file.startsWith("/media/") ? rendered : dist, file), contentType: types[path.extname(file)] });
        if (Object.hasOwn(byPath, file)) return route.fulfill({ path: path.join(dist, "index.html"), contentType: "text/html" });
      }
      errors.push("Unexpected request " + url);
      await route.abort();
    });
    try {
      const page = await context.newPage();
      page.on("pageerror", error => errors.push(error.message));
      for (const [width, height] of [[320, 740], [390, 844], [768, 900], [1280, 900]]) {
        const label = id + " at " + width;
        await page.setViewportSize({ width, height });
        await page.goto(origin);
        const frame = page.frameLocator('iframe[title="Website design"]');
        const header = page.locator("header");
        const footer = page.locator("footer");
        for (const key of ["home", "services", "guide"]) {
          if (key !== "home") await header.getByRole("link", { name: navigation[key === "services" ? 0 : 1].label, exact: true }).click();
          const title = frame.locator("h1");
          await title.waitFor();
          assert.equal(new URL(page.url()).pathname, routes[key], label + " " + key);
          assert.equal(await title.count(), 1);
          await footer.getByRole("link", { name: data.home.website.brand_name, exact: true }).waitFor();
          assert.equal(await header.locator("nav a").count(), 3);
          assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true, label + ": shared layout overflow");
          assert.equal(await frame.locator("html").evaluate(el => el.scrollWidth <= el.clientWidth + 1), true, label + ": page overflow");
          if (key === "home") {
            assert.equal(await title.textContent(), data.home.website.headline);
            const photo = frame.locator('img[src^="/media/"]').first();
            await photo.evaluate(async el => { await el.decode(); });
            await frame.locator('[data-ff-booking="true"] form').waitFor();
            if (values["update-previews"] && (width === 390 || width === 1280)) await photograph(page, id, width === 390 ? "mobile" : "desktop");
          } else if (key === "services") {
            assert.equal(await frame.locator(".service-list li").count(), data.home.website.services.length);
          } else {
            assert.equal(await frame.locator(".guide-inner > *").count(), 3);
            const detail = frame.locator(".guide-inner details").first();
            if (await detail.count()) {
              await detail.locator("summary").click();
              assert.equal(await detail.getAttribute("open"), "");
            }
          }
        }
        await header.getByRole("link", { name: navigation[2].label, exact: true }).click();
        await frame.locator("#booking form").waitFor();
        assert.equal(new URL(page.url()).pathname, "/");
        assert.match(new URL(page.url()).hash + new URL(page.url()).search, /booking/, label + ": booking anchor");
      }
      assert.deepEqual(errors, [], id);
      console.log("PASS", id, "Home, service and guide navigation, booking anchor, mobile and desktop");
    } finally { await context.close(); }
  }
} finally { await browser.close(); }
