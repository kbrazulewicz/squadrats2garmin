# TODO

## 1. Stream OSM XML in `grid` CLI (`src/squadrats2garmin/common/squadrats.py`)

`generate_osm(job)` currently builds a full `xml.etree.ElementTree` DOM in memory (`document = ET.Element("osm", ...)` + `ET.ElementTree(document).write(...)`).

### Tasks

- [ ] Refactor `generate_osm(job)` in `src/squadrats2garmin/common/squadrats.py` to stream nodes and ways directly using `OSMXMLWriter` from `squadrats2garmin.common.osm`.
- [ ] Keep optional sorted output support (`pretty_print` / deterministic ordering) without constructing an `ET.ElementTree` DOM.
- [ ] Add a memory-bounded unit test for `generate_osm(job)` on a large region polygon (e.g., `PL-Poland-67097-points.geojson`).

---

## 2. Stream GeoJSON Input Parsing (`src/squadrats2garmin/common/visited.py`)

`SquadratsGeoJsonProvider` currently uses `json.load(source)`, which loads the entire GeoJSON file into memory at once—including unused features (`squadrats-outline`, `yard`, `yardinho`, `backyards`, `backyardinhos`)—before `GeoJSONOSMProducer` iterates over them.

### Tasks

- [x] Switch `SquadratsGeoJsonProvider` (or add a streaming feature provider) to parse GeoJSON incrementally (e.g., via `ijson.items(source, "features.item")`), yielding one feature at a time from a binary stream (`geojson_blob.open("rb", chunk_size=...)`).
- [x] Skip unused features immediately without retaining their coordinate arrays in memory.
- [x] Keep peak memory bounded to the largest single feature rather than the entire GeoJSON file, and tighten `MAX_PEAK_MEMORY_BYTES` in `tests/test_visited.py` accordingly.
