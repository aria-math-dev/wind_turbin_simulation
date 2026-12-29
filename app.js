import { EXPOSURE, SCENARIOS, simulateWind } from "./simulation.js";

const form = document.querySelector("#simulation-form");
const error = document.querySelector("#form-error");
const flowLines = document.querySelector("#flow-lines");
const directionMarker = document.querySelector("#wind-direction-label");
const scenarioHint = document.querySelector("#scenario-hint");

const weatherHints = {
  steady: "Typical, steady conditions with no precipitation.",
  gust: "A passing gust front with moderate rain and stronger peak winds.",
  storm: "A severe storm scenario with heavy rain and elevated gusts.",
};

const directionName = (degrees) => {
  const names = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
  return names[Math.round(degrees / 45) % names.length];
};

function createWindLines(direction) {
  const flowAngle = (direction + 90) % 360;
  flowLines.replaceChildren();
  flowLines.setAttribute("transform", `rotate(${flowAngle} 360 190)`);

  for (let index = 0; index < 9; index += 1) {
    const y = 28 + index * 41;
    const line = document.createElementNS("http://www.w3.org/2000/svg", "path");
    line.setAttribute("d", `M -75 ${y} H 795`);
    line.setAttribute("class", "flow-path");
    flowLines.append(line);
  }

  const labelAngle = ((direction + 90) * Math.PI) / 180;
  const labelX = 360 - Math.cos(labelAngle) * 112;
  const labelY = 190 - Math.sin(labelAngle) * 112;
  directionMarker.setAttribute("transform", `translate(${labelX} ${labelY})`);
  directionMarker.querySelector("text").textContent = directionName(direction);
}

function showResults(result) {
  document.querySelector("#study-title").textContent =
    `${result.exposure.label} · ${result.scenario.label.toLowerCase()}`;
  document.querySelector("#peak-speed").textContent = result.peakSpeed.toFixed(1);
  document.querySelector("#pressure").textContent = result.pressure.toFixed(2);
  document.querySelector("#facade-force").textContent =
    result.facadeForce >= 10000
      ? `${(result.facadeForce / 1000).toFixed(1)}k`
      : result.facadeForce.toFixed(0);
  document.querySelector("#facade-area").textContent =
    `Windward facade · ${result.facadeArea.toLocaleString()} m²`;
  document.querySelector("#gust-summary").textContent =
    `${result.scenario.gustFactor.toFixed(2)}× scenario gust factor`;
  document.querySelector("#map-dimensions").textContent =
    `${result.facadeWidth} × ${result.buildingLength} m`;
  document.querySelector("#rain-legend").textContent =
    `Precipitation: ${result.scenario.rain} mm/h`;
  document.querySelector("#map-desc").textContent =
    `Illustrative wind is coming from ${directionName(result.direction)}. The building footprint measures ${result.facadeWidth} by ${result.buildingLength} meters.`;
  scenarioHint.textContent = weatherHints[form.elements.scenario.value];
  createWindLines(result.direction);
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  error.hidden = true;

  const data = new FormData(form);
  try {
    const result = simulateWind({
      windSpeed: data.get("windSpeed"),
      direction: data.get("direction"),
      height: data.get("height"),
      width: data.get("width"),
      length: data.get("length"),
      exposure: data.get("exposure"),
      scenario: data.get("scenario"),
    });
    showResults(result);
  } catch (caught) {
    error.textContent = caught.message;
    error.hidden = false;
  }
});

form.elements.scenario.addEventListener("change", () => {
  scenarioHint.textContent = weatherHints[form.elements.scenario.value];
});

form.requestSubmit();
