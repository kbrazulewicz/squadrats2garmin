# squadrats2garmin

`squadrats2garmin` is a Python CLI toolset that generates Garmin-compatible `.img` map overlays for [Squadrats](https://squadrats.com) collectors, rendering Squadrat and Squadratinho grids as well as visited Squadrats/Squadratinhos on Garmin bike computers, handhelds, and smartwatches via OSM XML and `mkgmap`.

## Key Components

- **CLI Entry Points** (`src/squadrats2garmin/`):
  - `grid` (`squadrats2garmin.py`) — Generates Squadrat and Squadratinho grid overlays as OSM XML for configured regions and compiles them into Garmin `.img` files.
  - `visited` (`visited_squadrats.py`) — Generates Garmin `.img` overlays of visited Squadrats/Squadratinhos and trophies from a Squadrats user ID, GeoJSON, or KML input.
  - `poly` (`poly_download.py`) — Downloads country/region boundary polygons (GeoJSON/POLY) from OpenStreetMap / Overpass API.
- **Core Library** (`src/squadrats2garmin/common/`):
  - `osm.py` — Streaming OSM 0.6 XML writer (`OSMXMLWriter`) and `OSMProducer` / `AbstractOSMProducer` abstractions.
  - `squadrats.py` — Grid OSM generation (`generate_osm`) and Squadrats API client (`SquadratsClient`).
  - `visited.py` — GeoJSON loading and streaming visited-tile / center-point OSM generation (`GeoJSONOSMProducer`).
  - `mkgmap.py` — `mkgmap` configuration generation and `.img` build orchestration (`RegionConfig`, `VisitedSquadratsConfig`).
  - `tile.py`, `poly.py`, `region.py`, `job.py` — Tile/zoom math (Squadrats zoom 14, Squadratinhos zoom 17), polygon loading/clipping via Shapely, region indexing, and job definitions.
- **Map Styling & Region Configs**:
  - `src/squadrats2garmin/config/mkgmap/` — `mkgmap` styles and TYP files (defining colors and rendering rules for Garmin devices).
  - `config/` — Per-country/region JSON job configs and GeoJSON boundary polygons (`config/polygons/`).
- **Build, Packaging & Testing**:
  - `justfile` — Task runner recipes for running tests, building wheels/Docker images, compiling TYP files, generating maps, and uploading to Garmin Edge/Fenix devices.
  - `docker/` — Container setup (`Dockerfile`, entrypoint, `mkgmap` scripts) for running `visited` map generation.
  - `tests/` — `pytest` unit and benchmark tests (run via `just test` or `uv run --all-groups pytest`).

## Workflow Rules

- Before implementing a new feature, ask the user whether development should be done on a separate branch.
- Before merging to `main` / `master`, ask the user if the project version should be bumped.
- If the project version is being bumped, add a summary of the changes to `CHANGELOG.md`.
