export const EXPOSURE = Object.freeze({
  urban: { label: "Dense urban", multiplier: 0.78 },
  suburban: { label: "Suburban", multiplier: 0.9 },
  open: { label: "Open terrain", multiplier: 1 },
  coastal: { label: "Exposed coastal", multiplier: 1.1 },
});

export const SCENARIOS = Object.freeze({
  steady: { label: "Steady breeze", multiplier: 1, gustFactor: 1.15, rain: 0, weather: "clear" },
  gust: { label: "Gust front", multiplier: 1.12, gustFactor: 1.35, rain: 8, weather: "showers" },
  storm: { label: "Severe storm", multiplier: 1.25, gustFactor: 1.5, rain: 25, weather: "heavy rain" },
});

function finiteInRange(value, name, min, max) {
  const number = Number(value);
  if (!Number.isFinite(number) || number < min || number > max) {
    throw new RangeError(`${name} must be between ${min} and ${max}.`);
  }
  return number;
}

export function simulateWind({
  windSpeed,
  direction,
  height,
  width,
  length,
  exposure,
  scenario,
}) {
  const speed = finiteInRange(windSpeed, "Wind speed", 1, 90);
  const bearing = finiteInRange(direction, "Wind direction", 0, 359);
  const buildingHeight = finiteInRange(height, "Building height", 3, 300);
  const facadeWidth = finiteInRange(width, "Facade width", 3, 250);
  const buildingLength = finiteInRange(length, "Building depth", 3, 250);
  const terrain = EXPOSURE[exposure];
  const conditions = SCENARIOS[scenario];

  if (!terrain || !conditions) {
    throw new RangeError("Choose a supported terrain and weather scenario.");
  }

  const roofSpeed = speed * terrain.multiplier * conditions.multiplier;
  const peakSpeed = roofSpeed * conditions.gustFactor;
  const pressure = 0.000613 * peakSpeed ** 2;
  const facadeArea = buildingHeight * facadeWidth;
  const facadeForce = pressure * 1.3 * facadeArea;

  return {
    direction: bearing,
    exposure: terrain,
    scenario: conditions,
    roofSpeed,
    peakSpeed,
    pressure,
    facadeArea,
    facadeForce,
    buildingHeight,
    facadeWidth,
    buildingLength,
  };
}
