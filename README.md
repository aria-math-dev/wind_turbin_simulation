# Windform

Windform is a lightweight browser-based concept for exploring how simplified wind and weather scenarios interact with building massing. Adjust the reference wind, direction, terrain, weather, and building dimensions to view an illustrative flow field and conceptual pressure and facade-force estimates.

## Run locally

Open `index.html` in a modern browser, or serve this directory with any static web server. The app has no build step or runtime dependencies.

Run the focused calculation tests with Node.js:

```sh
node --test
```

## Important limitations

This is an educational design-exploration tool, not a weather forecast, validated simulation, code-compliant wind-load calculator, or structural safety assessment. It does not perform computational fluid dynamics or account for local code factors, terrain data, neighboring structures in detail, topography, or pressure coefficients validated for a specific building. The wind-flow illustration is schematic and not a computed flow field. Use applicable local standards and consult a qualified wind engineer before making design or safety decisions.