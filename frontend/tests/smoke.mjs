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

await Promise.all([ready("http://127.0.0.1:8000/health"), ready("http://localhost:3000")]);
const browser = await chromium.launch({ args: ["--enable-unsafe-swiftshader", "--use-angle=swiftshader"] });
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

  const first = await simulate(() => page.goto("http://localhost:3000"));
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

  await btn("Compare").click();
  await page.getByText(/Top Ranked:/).waitFor({ timeout: 20000 });
  await page.locator(".polar-svg").waitFor({ timeout: 20000 });

  await btn("History").click();
  await btn("Save current case").click();
  await page.getByRole("button", { name: "Load" }).first().waitFor({ timeout: 20000 });
  await page.getByRole("button", { name: "Load" }).first().click();
  await settled();

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(800);
  await simulate(() => btn(/Surge Event/).click());
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1));
  assert.deepEqual(errors, []);
  console.log("Light CAD UI + Backend E2E smoke tests passed");
} finally {
  await browser.close();
}
