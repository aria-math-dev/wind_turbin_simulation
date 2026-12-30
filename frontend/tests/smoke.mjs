import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { chromium } from "playwright";

async function ready(url) {
  for (let i=0;i<60;i++) {
    if (await fetch(url).then(r=>r.ok).catch(()=>false)) return;
    await new Promise(resolve=>setTimeout(resolve,500));
  }
  throw new Error("Server unavailable at "+url);
}
await Promise.all([ready("http://127.0.0.1:8000/health"),ready("http://localhost:3000")]);
const browser = await chromium.launch({ args:["--enable-unsafe-swiftshader","--use-angle=swiftshader"] });
try {
  const page = await browser.newPage({viewport:{width:1440,height:900}});
  const errors = [];
  page.on("pageerror",e=>errors.push(e.message));
  page.on("console",m=>{ if(m.type()==="error") console.log("Client error",m.text().slice(0,600)); });
  const btn = name => page.getByRole("button",{name});
  const settled = () => page.locator("button.primary:enabled").waitFor({timeout:20000});
  const simulate = async action => {
    const response = page.waitForResponse(r=>r.url().endsWith("/api/simulate"));
    await action();
    const r = await response;
    assert.equal(r.status(),200);
    await settled();
    return r.json();
  };
  const first = await simulate(()=>page.goto("http://localhost:3000"));
  await page.locator("canvas[data-engine]").waitFor({timeout:20000});
  await page.waitForTimeout(2200);
  await btn("Pressure").click();
  await btn("Pressure").click();
  await btn("Expand view").click();
  await btn("Exit full view").click();
  const edited = await simulate(()=>page.getByRole("slider",{name:"Corner chamfer"}).press("End"));
  assert.notEqual(edited.risk.resilience_score,first.risk.resilience_score);
  console.log("Score",first.risk.resilience_score,"to",edited.risk.resilience_score);
  await simulate(()=>btn(/Super Cyclone/).click());
  await btn("View report").click();
  for (const type of ["JSON","HTML"]) {
    const waiting = page.waitForEvent("download");
    await btn(type).click();
    const download = await waiting;
    const text = await readFile(await download.path(),"utf8");
    if(type==="JSON") {
      const report = JSON.parse(text);
      assert.equal(report.input.wind.speed_m_s,280/3.6);
      assert.ok(report.derived.estimated_surge_moment_kn_m>0);
      assert.ok(report.result.risk.critical_zones.length>0);
    } else assert.match(text,/Surface pressures/);
  }
  await btn("Close report").click();
  await simulate(()=>btn(/Coastal Surge/).click());
  await page.getByRole("slider",{name:"Wind angle"}).press("End");
  await btn("Pause animation").click();
  await btn("Resume animation").click();
  await simulate(()=>btn("Reset simulation").click());
  await page.setViewportSize({width:390,height:844});
  await page.waitForTimeout(900);
  await simulate(()=>page.getByRole("slider",{name:"Stilt height"}).press("End"));
  await simulate(()=>page.getByRole("slider",{name:"Taper ratio"}).press("End"));
  await simulate(()=>page.getByRole("slider",{name:"Roof pitch"}).press("End"));
  await simulate(()=>page.getByRole("slider",{name:"Terrain"}).press("End"));
  await simulate(()=>page.getByRole("slider",{name:"Surge height"}).press("End"));
  await simulate(()=>page.getByRole("slider",{name:"Wind speed"}).press("Home"));
  await simulate(()=>page.getByRole("spinbutton",{name:/Base shear capacity/}).fill("500"));
  await page.getByText("Assessed loads").waitFor();
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.deepEqual(errors,[]);
  console.log("Production UI + API smoke tests passed");
} finally { await browser.close(); }
