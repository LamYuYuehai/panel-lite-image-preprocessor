"use strict";
const assert = require("node:assert/strict"),
  fs = require("node:fs/promises"),
  sync = require("node:fs"),
  http = require("node:http"),
  path = require("node:path");
let playwright;
try {
  playwright = require("playwright");
} catch {
  playwright = require(
    process.env.PLAYWRIGHT_PACKAGE ||
      "C:/Users/41892/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright",
  );
}
(async () => {
  const root = path.resolve(__dirname, "..");
  let server;
  let base = process.env.SITE_BASE;
  if (!base) {
    server = http.createServer(async (req, res) => {
      try {
        let f = path.join(
          root,
          decodeURIComponent(new URL(req.url, "http://localhost").pathname),
        );
        if (!f.startsWith(root + path.sep)) {
          res.writeHead(403);
          return res.end();
        }
        if (sync.existsSync(f) && sync.statSync(f).isDirectory())
          f = path.join(f, "index.html");
        if (!sync.existsSync(f)) {
          res.writeHead(404);
          return res.end();
        }
        res.setHeader(
          "Content-Type",
          {
            ".html": "text/html; charset=utf-8",
            ".js": "text/javascript; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".json": "application/json",
            ".zip": "application/zip",
          }[path.extname(f)] || "application/octet-stream",
        );
        sync.createReadStream(f).pipe(res);
      } catch {
        res.writeHead(500);
        res.end();
      }
    });
    await new Promise((r) => server.listen(0, "127.0.0.1", r));
    base = "http://127.0.0.1:" + server.address().port + "/";
  }
  base = base.replace(/\/?$/, "/");
  const out = path.join(
    root,
    "validation",
    process.env.SITE_BASE ? "plug-optimizer-live" : "plug-optimizer-local",
  );
  await fs.mkdir(out, { recursive: true });
  const executablePath =
    process.env.EDGE_BINARY ||
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
  const browser = await playwright.chromium.launch({
    ...(sync.existsSync(executablePath) ? { executablePath } : {}),
    headless: true,
    args: [
      "--enable-webgl",
      "--use-angle=swiftshader",
      "--enable-unsafe-swiftshader",
      "--allow-file-access-from-files",
    ],
  });
  const evidence = {
    base,
    tests: [],
    errors: [],
    externalRequests: [],
    languages: {},
  };
  const pass = (s) => {
    evidence.tests.push(s);
    console.log("PASS", s);
  };
  try {
    const context = await browser.newContext({
      viewport: { width: 1680, height: 1100 },
      acceptDownloads: true,
    });
    const page = await context.newPage();
    page.on("pageerror", (e) => evidence.errors.push(e.stack));
    page.on("dialog", (d) =>
      d.type() === "prompt" ? d.accept("Trial 应用・試作") : d.accept(),
    );
    const origin = new URL(base).origin;
    page.on("request", (r) => {
      if (
        !r.url().startsWith(origin) &&
        !r.url().startsWith("blob:") &&
        !r.url().startsWith("data:")
      )
        evidence.externalRequests.push(r.url());
    });
    await page.goto(base);
    await page.waitForSelector('[data-tool="plug-optimizer"]');
    assert.equal(await page.locator("#tools .card").count(), 4);
    for (const locale of ["en", "ja", "zh"]) {
      await page.locator("#hub-language").selectOption(locale);
      const card = page.locator('[data-tool="plug-optimizer"]');
      assert((await card.innerText()).length > 120);
      assert(
        (await card.locator("a").first().getAttribute("href")).endsWith(
          "tools/plug-optimizer/",
        ),
      );
      assert.equal(await card.locator("a").count(), 3);
    }
    pass(
      "Tool Center contains four tools and three localized optimizer actions",
    );
    await page.goto(base + "tools/plug-optimizer/?lang=en");
    await page.waitForSelector(".hole");
    assert.equal(await page.locator(".hole").count(), 4116);
    await page.locator("#projectName").fill("应用・試作 / Pilot <001>");
    await page.locator("#projectName").blur();
    await page.locator("#compare").click();
    await page.waitForFunction(
      () => !busy && project.solutions.length === 2,
      null,
      { timeout: 60000 },
    );
    const solved = await page.evaluate(() =>
      project.solutions.map((r) => ({
        mode: r.mode,
        status: r.status,
        ready: r.ready,
        label: r.label,
        validation: r.validation,
        metrics: r.metrics,
      })),
    );
    assert(
      solved.every(
        (r) =>
          r.validation.valid &&
          r.validation.covered === 2497 &&
          r.validation.incorrect === 0,
      ),
    );
    assert(solved.every((r) => !r.ready && r.status !== "OPTIMAL"));
    pass("Both modes pass independent validation for all 2497 required holes");
    await page.locator("#leftView").hover();
    await page.mouse.wheel(0, -120);
    await page.waitForTimeout(100);
    const boxes = await page
      .locator(".viewport svg")
      .evaluateAll((a) => a.map((s) => s.getAttribute("viewBox")));
    assert.equal(boxes[0], boxes[1]);
    const geometry = await page.evaluate(() =>
      JSON.stringify({
        panel: project.panel,
        pattern: project.pattern,
        rects: project.rects,
        materials: project.materials,
        solutions: project.solutions,
        name: project.name,
      }),
    );
    await page.locator("#plan tr[data-piece]").first().click();
    const selectedId = await page.evaluate(() => selected);
    await page.locator('[data-view="3d"]').click();
    const canvas = page.locator("#leftView canvas");
    await canvas.hover();
    await page.mouse.down();
    await page.mouse.move(900, 470, { steps: 3 });
    await page.mouse.up();
    await page.mouse.wheel(0, -80);
    await page.locator("#opacity3d").fill("75");
    await page.locator("#opacity3d").dispatchEvent("change");
    const camera = await page.evaluate(() =>
      JSON.stringify(three.map((x) => x.getState())),
    );
    for (const locale of ["ja", "zh", "en"]) {
      await page.locator("#language").selectOption(locale);
      assert.equal(await page.evaluate(() => selected), selectedId);
      assert.equal(
        await page.evaluate(() =>
          JSON.stringify({
            panel: project.panel,
            pattern: project.pattern,
            rects: project.rects,
            materials: project.materials,
            solutions: project.solutions,
            name: project.name,
          }),
        ),
        geometry,
      );
      assert.equal(
        await page.evaluate(() =>
          JSON.stringify(three.map((x) => x.getState())),
        ),
        camera,
      );
      assert.equal(await page.locator("#opacity3d").inputValue(), "75");
      assert.equal(
        await page.locator("#projectName").inputValue(),
        "应用・試作 / Pilot <001>",
      );
      assert.equal(
        await page.locator("html").getAttribute("lang"),
        locale === "zh" ? "zh-CN" : locale,
      );
    }
    pass(
      "Language switching preserves all project data, selection, 3D camera and opacity",
    );
    await page.locator('[data-view="compare"]').click();
    assert.equal(
      await page.locator(".viewport svg").first().getAttribute("viewBox"),
      boxes[0],
    );
    await page.locator("#compare3d").check();
    assert.equal(await page.locator("#views canvas").count(), 2);
    await page.locator("#compare3d").uncheck();
    pass("2D zoom survives language changes and dual 3D works");
    for (const locale of ["en", "ja", "zh"]) {
      await page.locator("#language").selectOption(locale);
      await page.locator('[data-template="0"]').click();
      assert.equal(
        await page.locator("#tplDirection").inputValue(),
        "Horizontal",
      );
      assert.equal(
        JSON.parse(await page.locator("#templatePoints").inputValue()).length,
        143,
      );
      await page.locator("#closeDialog").click();
      assert.equal(
        await page.evaluate(() => project.materials[0].direction),
        "Horizontal",
      );
      const folder = path.join(out, locale);
      await fs.mkdir(folder, { recursive: true });
      for (const type of ["SVG", "CSV", "PDF"]) {
        const event = page.waitForEvent("download", { timeout: 60000 });
        await page.locator(`[data-export="${type}"]`).click();
        const download = await event;
        const file = path.join(folder, download.suggestedFilename());
        await download.saveAs(file);
        const bytes = await fs.readFile(file);
        if (type === "PDF") {
          assert.equal(bytes.subarray(0, 5).toString(), "%PDF-");
          assert(bytes.length > 100000);
        }
        if (type === "SVG") {
          const xml = bytes.toString();
          assert.equal((xml.match(/class="hole"/g) || []).length, 4116);
          assert(xml.includes("应用・試作 / Pilot &lt;001&gt;"));
          assert(xml.includes(`xml:lang="${locale}"`));
        }
        if (type === "CSV") {
          assert(bytes.toString().includes("C01-R01"));
          assert(bytes.toString().includes("应用・試作 / Pilot <001>"));
        }
      }
      const untranslated = await page.evaluate(() => [...PlugI18n.missing]);
      assert.deepEqual(untranslated, []);
      evidence.languages[locale] = {
        metrics: await page.evaluate(() => current.metrics),
        missing: untranslated,
      };
    }
    pass(
      "English/Japanese/Chinese templates, SVG, CSV and multilingual PDF exports",
    );
    const pngEvent = page.waitForEvent("download");
    await page.locator('[data-export="PNG"]').click();
    await (await pngEvent).saveAs(path.join(out, "layout.png"));
    const comparison = page.waitForEvent("download", { timeout: 60000 });
    await page.locator("#comparisonPdf").click();
    await (await comparison).saveAs(path.join(out, "comparison.pdf"));
    await page.screenshot({ path: path.join(out, "workspace-zh.png") });
    pass("PNG and two-solution comparison PDF export");
    const save = page.waitForEvent("download");
    await page.locator("#save").click();
    const savedPath = path.join(out, "project.json");
    await (await save).saveAs(savedPath);
    const saved = JSON.parse(await fs.readFile(savedPath, "utf8"));
    assert.equal(saved.name, "应用・試作 / Pilot <001>");
    assert(saved.solutions.every((r) => r.validation.valid));
    await page.locator("#archiveSolution").click();
    assert.equal(await page.evaluate(() => project.archives.length), 1);
    await page.locator('[data-archive="0"]').click();
    pass(
      "JSON preserves user text; saved solution can be archived and selected",
    );
    await page.locator("#language").selectOption("en");
    await page.locator("#referenceRole").selectOption("width");
    assert((await page.locator("#notice").innerText()).includes("11.000000"));
    assert(
      (await page.locator("#notice").innerText()).includes(
        "Horizontal dimension-chain error",
      ),
    );
    await page.locator("#language").selectOption("ja");
    assert(
      (await page.locator("#notice").innerText()).includes("水平寸法連鎖"),
    );
    const chooser = page.waitForEvent("filechooser");
    await page.locator("#load").click();
    await (await chooser).setFiles(savedPath);
    await page.waitForFunction(() => current?.validation.valid);
    await page.locator("#optimize").click();
    await page.locator("#cancel").click();
    assert(!(await page.evaluate(() => busy)));
    pass("Localized 62 mm conflict, JSON reload validation and cancellation");
    for (const locale of ["en", "ja", "zh"]) {
      await page.goto(base + "tools/plug-optimizer/guide.html?lang=" + locale);
      await page.waitForSelector(
        '[data-guide-locale="' + locale + '"]:visible',
      );
      assert.equal(
        await page.locator("[data-guide-locale]:visible").count(),
        1,
      );
      assert(
        (
          await page
            .locator('[data-guide-locale="' + locale + '"]:visible')
            .innerText()
        ).includes("62 mm"),
      );
      assert(
        (
          await page.locator("[data-tool-link]").first().getAttribute("href")
        ).endsWith("lang=" + locale),
      );
    }
    pass("Three-language guide and language-preserving tool links");
    const zip = await context.request.get(
      base + "tools/plug-optimizer/PanelPlugLayoutOptimizer-v1.1.0.zip",
    );
    assert(zip.ok());
    const bundle = await zip.body();
    assert.equal(bundle.subarray(0, 2).toString(), "PK");
    pass("Standalone offline ZIP is served by the tool page");
    if (!process.env.SITE_BASE) {
      const offline = await context.newPage();
      await offline.goto(
        "file:///" +
          path
            .join(root, "tools/plug-optimizer/index.html")
            .replace(/\\/g, "/"),
      );
      await offline.waitForSelector(".hole");
      assert.equal(await offline.locator(".hole").count(), 4116);
      await offline.close();
      pass("Standalone file:// startup remains functional");
    }
    assert.deepEqual(evidence.errors, []);
    assert.deepEqual(evidence.externalRequests, []);
    pass("No page exceptions or cross-origin requests");
    evidence.solved = solved;
    await fs.writeFile(
      path.join(out, "results.json"),
      JSON.stringify(evidence, null, 2),
    );
    console.log(
      JSON.stringify({
        base,
        passed: evidence.tests.length,
        errors: evidence.errors,
      }),
    );
  } finally {
    await browser.close();
    server?.close();
  }
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
