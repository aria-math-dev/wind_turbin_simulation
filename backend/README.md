# Wind and surge screening API

Run from the repository root with Python 3.11. On Windows use
`.venv\Scripts\python.exe` in place of `.venv/bin/python` and `py -3.11` to create the environment.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m pytest -q -s backend/tests
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

`GET /health` returns `{"status":"ok"}`. Open `http://127.0.0.1:8000/docs`
for the full request schema. Browser access is enabled for `http://localhost:3000`.

## POST /simulate

```json
{
  "building": {
    "width": 20, "depth": 16, "height": 12, "corner_chamfer": 2,
    "taper_ratio": 0.25, "roof_pitch": 15, "stilt_height": 3
  },
  "wind": {"speed_m_s": 44, "terrain": "coastal"},
  "surge": {"depth_m": 2, "froude": 0.7, "shear_capacity_kn": 300},
  "materials": {"glass": "annealed_6mm", "roof": "standing_seam_cyclone_clips"}
}
```

`{"building":{}}` uses defaults. The example capacity is illustrative. Supply a project-specific
capacity for a combined check. Dimensions and chamfer setbacks are metres. Height runs from
floor to eaves, excluding stilts and gable rise. Taper is the fractional reduction in plan
dimensions at the eaves. Pitch is in degrees. Wind and water approach along +x (depth).
Width runs along y, with grade at z = 0 and plan centred at the origin.

For an upload, replace `building` with `"mesh": {"format":"stl","data_base64":"..."}`
or use `"obj"`. Send the base64 file contents without a data URL prefix. Use a closed
z-up solid in metres, up to 5,000 triangles and 2,000,000 encoded characters. The solver
centres the model and places its lowest point at grade. Flow uses the actual mesh.
Imported load estimates assume an unmitigated ground-bearing envelope and use bounding
dimensions. No chamfer, taper, stilts or gable parameters are inferred from uploads.

## Interpreting results

- `wind.vectors` rows are [x, y, z, u, v, w] in metres and m/s. A 48 x 32 x 32
  potential correction diverts a terrain power-law profile around solid cells, followed
  by a decaying wake deficit. Input speed is the reference gust at 10 m.
- `wind.surfaces` gives the peak sampled load per zone. `cp` is the external coefficient.
  `pressure_kpa` includes internal pressure and mitigation. Negative indicates suction.
  The IS 875 cyclonic small-area load model uses the supplied coefficient tables
  independently of grid velocities. The envelope retains the initiating glass load and
  checks positive internal pressure after windward failure.
- `surge.grid.depth_m[i][j]` corresponds to `x_m[i]` and `y_m[j]` at `elapsed_s`.
  The 40 x 30 flat-bed shallow-water grid starts at uniform incident depth and advances
  48 CFL-limited steps with reflecting solids. This is a transient snapshot. The load
  calculation uses the specified incident depth and Froude speed, independently of
  local run-up. Base shear sums hydrodynamic drag and unbalanced hydrostatic wall load
  in kN. Four square supports use explicit projected area. Breaking waves, debris,
  buoyancy and foundation response are excluded.
- `risk.critical_zones` lists onset and ultimate exceedances. The screening score is
  100 times the remaining margin to the worst ultimate limit, clipped to 0-100.
  Utilization is absolute net pressure divided by material capacity or total base
  shear divided by supplied shear capacity. With nonzero surge load and no capacity,
  `surge_assessed` is false and the score covers wind alone.

See [physics assumptions](../docs/physics_spec.md) and [coefficient tables](../config/building_codes.json).
Coarse cells can miss narrow details. Use these estimates for scenario comparisons only.
They do not establish structural safety or code compliance.
