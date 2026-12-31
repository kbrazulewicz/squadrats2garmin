# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.4.2] - 2026-12-31

### Added

- `COORD_DECIMAL_PLACES` constant (`8`) and `format_coord()` helper in `squadrats2garmin.common.osm` to standardize OSM XML coordinate formatting for `mkgmap` and OpenJDK `Double.parseDouble` fast-path parsing.
- Unit tests in `tests/test_osm.py` for `format_coord()` and node coordinate serialization, plus per-node coordinate format verification in `tests/test_visited.py`.
- Dependabot configuration (`.github/dependabot.yml`) for `github-actions` and `uv`.

### Changed

- Routed all OSM XML node coordinate serialization (`OSMXMLWriter.write_node`, `Node.get_element_attributes`, `node_to_xml`) through `format_coord()` (rounding to 8 decimal places, stripping trailing zeros/decimal point, avoiding scientific notation, and normalizing `-0` to `0`).
- Added `generator='Squadrats2Garmin'` attribute to the `<osm>` root element in `OSMXMLWriter` and updated `TestOSMXMLWriter.test_writes_nodes_ways_and_multipolygon` to assert only the `version` attribute.
- Pinned GitHub Actions in `.github/workflows/publish-pypi.yml` to version tags.

## [0.4.1] - 2026-12-28

### Added

- GitHub Actions workflow (`.github/workflows/publish-pypi.yml`) to run tests and automatically publish the Python wheel to PyPI via OIDC Trusted Publishing when `project.version` changes on `main`.
- Tracked `uv.lock` for reproducible dependency resolution in CI and local environments.

### Changed

- Updated `test_write_geojson` in `tests/test_squadrats.py` to write generated GeoJSON files to a temporary directory instead of a local `output/` directory.

## [0.4.0] - 2026-12-28

### Added

- Unit tests in `tests/test_visited.py` verifying `visited` CLI argument parsing (`-u`/`--user-id`, `-g`/`--geojson`, and rejection of `-k`/`--kml`).

### Removed

- KML input handling (`KMLOSMProducer`, `-k`/`--kml` CLI option, and unneeded imports) from `visited_squadrats.py`.
- Unused `fastkml` dependency from `pyproject.toml`.
- `visited-kml` recipe from `justfile`.

## [0.3.1] - 2026-12-26

### Added

- `ijson` dependency for incremental GeoJSON streaming.
- Unit tests in `tests/test_visited.py` covering `Path`, `str`, binary stream, and text stream inputs, unused-feature skipping, and invalid source type handling.
- `AGENTS.md` documenting project overview, key components, and workflow rules.

### Changed

- Switched `GeoJSONProvider`, `SquadratsGeoJsonProvider`, and `SquadratsTrophiesProvider` from full-file `json.load()` to streaming `iter_features()` via `ijson.items(..., "features.item", use_float=True)`.
- Added `stream: bool = False` support to `SquadratsClient.get_trophies()` so API trophy GeoJSON responses stream directly from `response.raw`.
- Updated `GeoJSONOSMProducer` to consume streamed features and immediately skip unused features (`squadrats-outline`, `yard`, `yardinho`, `backyards`, `backyardinhos`), lowering peak Python memory in `tests/test_visited.py` from ~39.9 MiB to ~31.6 MiB and tightening `MAX_PEAK_MEMORY_BYTES` to 36 MiB.

## [0.3.0] - 2026-12-26

### Added

- `OSMXMLWriter` in `squadrats2garmin.common.osm` for streaming OSM 0.6 XML directly to an output stream.
- Memory-bounded GeoJSON-to-OSM unit test with a Git LFS fixture (`tests/test_visited.py`, `.gitattributes`).
- Streaming unit tests for `OSMXMLWriter` and OSM producers (`tests/test_osm.py`, `tests/test_visited.py`).
- `TODO.md` tracking follow-up streaming OSM XML work for the `grid` CLI.

### Changed

- Refactored `AbstractOSMProducer`, `GeoJSONOSMProducer`, and `KMLOSMProducer` to stream XML elements directly to output streams instead of building an in-memory `xml.etree.ElementTree` DOM, reducing memory usage.
- Released processed GeoJSON features immediately in `GeoJSONOSMProducer` so their coordinates can be garbage-collected while streaming.
- Lowered verbose log messages in `SquadratsGeoJsonProvider` and `GeoJSONOSMProducer` from `INFO` to `DEBUG`.
- Enabled pytest live CLI logging (`log_cli = true`, `log_cli_level = "DEBUG"`) in `pyproject.toml`.
