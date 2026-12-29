import test from "node:test";
import assert from "node:assert/strict";

import { simulateWind } from "../simulation.js";

const baseline = {
  windSpeed: 28,
  direction: 270,
  height: 42,
  width: 36,
  length: 24,
  exposure: "open",
  scenario: "steady",
};

test("computes baseline pressure and windward facade force", () => {
  const result = simulateWind(baseline);
  const peakSpeed = 28 * 1.15;
  const pressure = 0.000613 * peakSpeed ** 2;

  assert.equal(result.peakSpeed, peakSpeed);
  assert.equal(result.pressure, pressure);
  assert.equal(result.facadeArea, 42 * 36);
  assert.equal(result.facadeForce, pressure * 1.3 * 42 * 36);
});

test("stronger weather and exposed terrain increase peak wind estimates", () => {
  const baselineResult = simulateWind(baseline);
  const stormResult = simulateWind({
    ...baseline,
    exposure: "coastal",
    scenario: "storm",
  });

  assert.ok(stormResult.peakSpeed > baselineResult.peakSpeed);
  assert.ok(stormResult.pressure > baselineResult.pressure);
  assert.equal(stormResult.scenario.rain, 25);
});

test("rejects out-of-range values and unsupported scenarios", () => {
  assert.throws(() => simulateWind({ ...baseline, windSpeed: 0 }), RangeError);
  assert.throws(() => simulateWind({ ...baseline, direction: 360 }), RangeError);
  assert.throws(() => simulateWind({ ...baseline, scenario: "unknown" }), RangeError);
});
