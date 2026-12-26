import gc
import logging
import tempfile
import tracemalloc
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from parameterized import parameterized

from squadrats2garmin.common.visited import GeoJSONOSMProducer, SquadratsGeoJsonProvider

logger = logging.getLogger(__name__)

class TestGeoJSONOSMProducer(unittest.TestCase):
    RESOURCE_DIR = Path(__file__).parent / "test_visited"

    # Enforced low-memory ceiling after switching GeoJSONOSMProducer to streaming XML.
    MAX_PEAK_MEMORY_BYTES = 50 * 1024 * 1024

    @parameterized.expand([
        ("P2NkzJ2UfnOGnq7DNaA1Y1JZYkl1_1798285436517.geojson", 16893, 204797)
    ])
    def test_geojson_to_osm_memory_and_structure(self, geojson: str, squadrats_count: int, squadratinhos_count: int):
        """Read GeoJSON, generate visited squares OSM XML, write it, and enforce peak memory."""
        geojson_path = self.RESOURCE_DIR / geojson
        self.assertTrue(
            geojson_path.is_file(),
            f"Missing GeoJSON fixture: {geojson_path}",
        )

        # TODO: Add a subprocess-based peak RSS check (e.g. via resource.getrusage / ps)
        # so native C/GEOS allocations from Shapely are also bounded alongside Python heap.
        with tempfile.TemporaryDirectory(prefix="test-visited-") as tmp_dir:
            osm_path = Path(tmp_dir) / "visited.osm"

            gc.collect()
            tracemalloc.start()
            try:
                with geojson_path.open("r", encoding="utf-8") as geojson_file:
                    producer = GeoJSONOSMProducer(
                        provider=SquadratsGeoJsonProvider(source=geojson_file)
                    )
                    with osm_path.open("w", encoding="utf-8") as osm_file:
                        producer.to_file(osm_file)

                _, peak_bytes = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()

            peak_mib = peak_bytes / (1024 * 1024)
            limit_mib = self.MAX_PEAK_MEMORY_BYTES / (1024 * 1024)
            logger.debug(
                "Peak Python memory during GeoJSON->OSM: %.1f MiB (limit: %.1f MiB)",
                peak_mib,
                limit_mib,
            )
            self.assertLessEqual(
                peak_bytes,
                self.MAX_PEAK_MEMORY_BYTES,
                f"Peak Python memory {peak_mib:.1f} MiB exceeded limit of {limit_mib:.1f} MiB",
            )

            self._assert_visited_osm(
                source=osm_path,
                squadrats_count=squadrats_count,
                squadratinhos_count=squadratinhos_count,
            )

    def _assert_visited_osm(self, source: Path, squadrats_count: int, squadratinhos_count: int):
        self.assertTrue(source.is_file())
        self.assertGreater(source.stat().st_size, 0)

        # Validate XML structure via streaming iterparse to avoid building a second DOM
        element_counts: Counter[str] = Counter()
        feature_names: Counter[str] = Counter()
        grid_centers: Counter[str] = Counter()
        root_version: str | None = None

        for event, elem in ET.iterparse(source, events=("start", "end")):
            if event == "start" and elem.tag == "osm" and root_version is None:
                root_version = elem.attrib.get("version")
            elif event == "end":
                element_counts[elem.tag] += 1
                if elem.tag == "tag":
                    key = elem.attrib.get("k")
                    val = elem.attrib.get("v", "")
                    if key == "name":
                        feature_names[val] += 1
                    elif key == "grid_center":
                        grid_centers[val] += 1
                if elem.tag in ("node", "way"):
                    elem.clear()

        self.assertEqual(root_version, "0.6")
        self.assertEqual(element_counts["osm"], 1)
        self.assertGreater(element_counts["node"], 0)
        self.assertGreater(element_counts["way"], 0)
        for expected_feature in ("squadrats", "squadratinhos", "ubersquadrat", "ubersquadratinho"):
            self.assertGreater(
                feature_names[expected_feature],
                0,
                f"Expected way tags for feature {expected_feature!r}",
            )
        self.assertEqual(grid_centers["14"], squadrats_count)
        self.assertEqual(grid_centers["17"], squadratinhos_count)

    def test_to_file_path_and_to_string_match(self):
        """Verify to_file(Path) and to_string() produce equivalent valid OSM XML."""
        synthetic_geojson = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": "ubersquadrat"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [18.5, 54.3],
                                [18.6, 54.3],
                                [18.6, 54.4],
                                [18.5, 54.4],
                                [18.5, 54.3],
                            ]
                        ],
                    },
                }
            ],
        }

        class _StaticProvider:
            def load(self) -> dict:
                return {
                    "type": "FeatureCollection",
                    "features": list(synthetic_geojson["features"]),
                }

        producer = GeoJSONOSMProducer(provider=_StaticProvider())
        xml_str = producer.to_string()
        with tempfile.TemporaryDirectory(prefix="test-visited-path-") as tmp_dir:
            out_path = Path(tmp_dir) / "out.osm"
            producer.to_file(out_path)
            self.assertEqual(out_path.read_text(encoding="utf-8"), xml_str)

        root = ET.fromstring(xml_str)
        self.assertEqual(root.tag, "osm")
        self.assertEqual(root.attrib.get("version"), "0.6")
        self.assertEqual(len(root.findall("node")), 4)
        ways = root.findall("way")
        self.assertEqual(len(ways), 1)
        self.assertEqual(len(ways[0].findall("nd")), 5)
        self.assertEqual(ways[0].findall("nd")[0].attrib["ref"], ways[0].findall("nd")[-1].attrib["ref"])


if __name__ == "__main__":
    unittest.main()
