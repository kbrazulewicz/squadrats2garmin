# TODO

## 1. Stream OSM XML in `grid` CLI (`src/squadrats2garmin/common/squadrats.py`)

`generate_osm(job)` currently builds a full `xml.etree.ElementTree` DOM in memory (`document = ET.Element("osm", ...)` + `ET.ElementTree(document).write(...)`).

### Tasks

- [ ] Refactor `generate_osm(job)` in `src/squadrats2garmin/common/squadrats.py` to stream nodes and ways directly using `OSMXMLWriter` from `squadrats2garmin.common.osm`.
- [ ] Keep optional sorted output support (`pretty_print` / deterministic ordering) without constructing an `ET.ElementTree` DOM.
- [ ] Add a memory-bounded unit test for `generate_osm(job)` on a large region polygon (e.g., `PL-Poland-67097-points.geojson`).
