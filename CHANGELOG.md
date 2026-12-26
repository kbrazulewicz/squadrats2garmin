# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
