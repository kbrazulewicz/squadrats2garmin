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

    # Initial 400 MiB baseline threshold; tighten once streaming XML generation is implemented.
    MAX_PEAK_MEMORY_BYTES = 400 * 1024 * 1024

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


if __name__ == "__main__":
    unittest.main()
