import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { chromium } from "playwright";

async function ready(url) {
  for (let i = 0; i < 60; i++) {
    if (await fetch(url).then((r) => r.ok).catch(() => false)) return;
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error("Server unavailable at " + url);
}

const base = process.env.E2E_URL || "http://127.0.0.1:3000";
const demo = process.env.DEMO === "1";
await ready(base);
await ready(base + "/api/health");
const meta = await (await fetch(base + "/api/v1/meta")).json();
assert.equal(meta.history_enabled, !demo);
assert.equal(meta.max_compare_candidates, demo ? 4 : 10);
assert.equal((await fetch(base + "/api/unsupported")).status, 404);
if (!demo) {
  const tooLarge = await fetch(base + "/api/simulate", {
    method: "POST", headers: { "content-type": "application/json" }, body: "x".repeat(2_000_001),
  });
  assert.equal(tooLarge.status, 413);
}
const browser = await chromium.launch({ executablePath: process.env.CHROME_PATH || undefined, args: ["--enable-unsafe-swiftshader", "--use-angle=swiftshader"] });
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") console.log("Client error:", m.text().slice(0, 600));
  });

  const btn = (name) => page.getByRole("button", { name });
  const settled = () => page.locator("button.report-btn:enabled").waitFor({ timeout: 20000 });
  const simulate = async (action) => {
    const response = page.waitForResponse((r) => r.url().endsWith("/api/simulate"));
    await action();
    const r = await response;
    assert.equal(r.status(), 200);
    await settled();
    return r.json();
  };

  // Initial load & WebGL scene
  const first = await simulate(() => page.goto(base));
  await page.locator("canvas[data-engine]").waitFor({ timeout: 20000 });
  await page.waitForTimeout(1500);

  await btn("Pressure").click();
  await btn("Pressure").click();
  await btn("Compass").click();
  await btn("Compass").click();
  await btn("Expand view").click();
  await btn("Exit full view").click();

  const resized = await simulate(() => page.getByRole("slider", { name: "Width (Y)" }).press("End"));
  assert.ok(resized.wind.base_shear_kn > first.wind.base_shear_kn);

  const angled = await simulate(() => page.getByRole("slider", { name: "Wind azimuth" }).press("ArrowRight"));
  assert.ok(angled.wind.angle_deg > 0);

  const scale = page.locator(".legend");
  assert.match(await scale.innerText(), /≥ \+5/);
  await simulate(() => page.getByRole("checkbox", { name: "Surge follows wind" }).uncheck());
  assert.equal(Number(await page.getByRole("slider", { name: "Surge angle" }).inputValue()), angled.wind.angle_deg);
  const split = await simulate(() => page.getByRole("slider", { name: "Surge angle" }).press("Home"));
  assert.equal(split.surge.angle_deg, 0);
  assert.equal(split.wind.angle_deg, angled.wind.angle_deg);

  // Super Cyclone + Report Drawer exports (JSON, MD, CSV, HTML)
  await simulate(() => btn(/Cat 5 Cyclone/).click());
  await btn("Report").click();
  for (const type of ["JSON", "MD", "CSV", "HTML"]) {
    const waiting = page.waitForEvent("download");
    await btn(type).click();
    const download = await waiting;
    const text = await readFile(await download.path(), "utf8");
    if (type === "JSON") {
      const report = JSON.parse(text);
      assert.ok(report.wind_assessment.peak_suction_kpa > 0);
      assert.ok(report.structural_combined.combined_overturning_moment_kn_m > 0);
    } else if (type === "MD") {
      assert.match(text, /# MDP Structural Wind & Coastal Surge Report/);
    } else if (type === "CSV") {
      assert.match(text, /^section,name,metric,value,unit/);
    } else {
      assert.match(text, /Surface Pressures/);
    }
  }
  await btn("Close report").click();

  // Pin current design from topbar and verify capability-bounded comparison in both modes.
  await btn("Pin current design to comparison").click();
  const compareReq = () => page.waitForResponse((r) => r.url().endsWith("/api/v1/compare") && r.status() === 200);
  const firstCompare = compareReq();
  await btn(/^Compare \(1\)$/).click();
  await firstCompare;
  await page.getByText(/Top Ranked:/).waitFor({ timeout: 20000 });
  await page.locator(".polar-svg").waitFor({ timeout: 20000 });
  await page.locator("td strong", { hasText: "Variant 1" }).waitFor({ timeout: 10000 });

  await page.getByLabel("Pin current design name").fill("Pinned Baseline");
  const secondCompare = compareReq();
  await btn("Pin Variant").click();
  await secondCompare;
  await page.locator("td strong", { hasText: "Pinned Baseline" }).waitFor({ timeout: 10000 });

  const refsOff = compareReq();
  await page.getByRole("checkbox", { name: "Include reference baselines" }).uncheck();
  await refsOff;
  const refsOn = compareReq();
  await page.getByRole("checkbox", { name: "Include reference baselines" }).check();
  await refsOn;

  const remove1 = compareReq();
  await btn("Remove Pinned Baseline").click();
  await remove1;
  const remove2 = compareReq();
  await btn("Remove Variant 1").click();
  await remove2;

  if (demo) {
    assert.equal(await btn("History").count(), 0);
    assert.equal((await fetch(base + "/api/v1/simulations")).status, 404);
    await btn("Viewport").click();
  } else {
    await btn("History").click();
    await btn("Save current case").click();
    await btn("Load").first().click();
    await settled();
    assert.equal(await page.getByRole("slider", { name: "Surge angle" }).inputValue(), "0");
  }

  // Reject invalid uploads before sending them to WebGL, then recover.
  const failed = page.waitForResponse((r) => r.url().endsWith("/api/simulate") && r.status() === 422);
  await page.locator('input[type="file"]').setInputFiles({
    name: "incomplete.obj", mimeType: "text/plain", buffer: Buffer.from("v 0 0 0"),
  });
  await failed;
  await page.getByText(/Expected a closed STL/).waitFor();
  assert.equal(await btn("Report").isDisabled(), true);
  await simulate(() => btn("Remove uploaded mesh").click());
  const obj = "v 0 0 0\nv 10 0 0\nv 0 12 0\nv 0 0 9\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n";
  await simulate(() => page.locator('input[type="file"]').setInputFiles({
    name: "tetra.obj", mimeType: "text/plain", buffer: Buffer.from(obj),
  }));
  assert.equal(await btn(/^Compare/).isDisabled(), true);
  assert.equal(await btn("Pin current design to comparison").isDisabled(), true);
  await simulate(() => btn("Remove uploaded mesh").click());
  assert.match(await scale.innerText(), /≥ \+5/);

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(800);
  await simulate(() => btn(/Surge Event/).click());
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
  const viewport = await page.locator(".viewport").boundingBox();
  const metrics = await page.locator(".telemetry").boundingBox();
  assert.ok(viewport && metrics && viewport.y + viewport.height <= metrics.y + 1,
    "The 3D viewport must not cover mobile load readings");
  assert.deepEqual(errors, []);
  console.log("Light CAD UI + Backend E2E smoke tests passed");
} finally {
  await browser.close();
}
