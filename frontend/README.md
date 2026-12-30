# Galeform

Next.js App Router interface for the repository's FastAPI wind and storm-surge model.
It uses TypeScript, Tailwind CSS, React Three Fiber, Drei and Three.js.

## Run locally

Start the [Python 3.11 API](../backend/README.md) on port 8000. From another terminal
at the repository root, use Node.js 22 and npm.

```sh
cd frontend
npm ci
npm run dev
```

Open http://localhost:3000. Next.js rewrites `/api/simulate` to the API at
`http://127.0.0.1:8000/simulate`. To point at another server, set
`SIMULATION_API_URL` to its base URL before starting development or building.

For production, run `npm run build`, then `npm start`. The browser smoke test
needs both servers. With them running, use `npx playwright install chromium --only-shell`
and `npm test` in this directory.

## Model and controls

- Storm presets are editable scenarios. The initial storm uses 110 km/h and 1 m
  of incident water. The super cyclone uses 280 km/h and 3 m. Coastal surge uses
  85 km/h and 4 m. All three use coastal terrain.
- The envelope measures 20 m across, 16 m along the flow and 12 m to the eaves
  above the floor. It uses tempered curtain-wall glass and standing-seam roofing
  with cyclone clips. The four design sliders use the API's SI units and taper fraction.
- Speed converts to m/s. The backend accepts fixed +X flow. Wind angle turns the
  model and streamlines together against the world grid. It cannot change loads.
- Streamlines follow the downsampled velocity grid. The translucent plane marks
  incident depth. Peak depth is the maximum simulated water level. Heatmap colours
  interpolate local zone peaks for visual comparison. The API supplies the score,
  weak zones and any warnings. Leave capacity blank for wind-only scoring under surge.
- Peak roof uplift is the largest negative net roof pressure expressed as a positive
  magnitude. The estimated surge overturning moment at grade adds the wall's
  hydrostatic force at one-third wetted wall height above the floor and the drag
  force at the projected-area-weighted centroid of submerged supports and wall.
  This uses the configured equal square-column and wall drag coefficients and
  slider depths below the full wall height. It excludes wind moments, waves and debris.
- JSON exports include the exact request, solver response and derived metrics.
  HTML reports are self-contained. Use the results for preliminary comparisons only.
