import gc
import io
import json
import logging
import tempfile
import tracemalloc
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from unittest import mock
from parameterized import parameterized

from squadrats2garmin.visited_squadrats import parse_args
from squadrats2garmin.common.visited import GeoJSONOSMProducer, SquadratsGeoJsonProvider

logger = logging.getLogger(__name__)

class TestGeoJSONOSMProducer(unittest.TestCase):
    RESOURCE_DIR = Path(__file__).parent / "test_visited"

    # Enforced low-memory ceiling after switching GeoJSONOSMProducer to streaming XML and GeoJSON.
    MAX_PEAK_MEMORY_BYTES = 36 * 1024 * 1024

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
                with geojson_path.open("rb") as geojson_file:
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
                if elem.tag == "node":
                    for attr in ("lat", "lon"):
                        val = elem.attrib[attr]
                        self.assertNotIn("e", val.lower(), f"Scientific notation in {attr}={val!r}")
                        self.assertNotEqual(val, "-0", f"Negative zero in {attr}={val!r}")
                        if "." in val:
                            frac = val.split(".", 1)[1]
                            self.assertLessEqual(len(frac), 8, f">8 fractional digits in {attr}={val!r}")
                        sig_digits = val.lstrip("-").replace(".", "").lstrip("0")
                        self.assertLessEqual(len(sig_digits), 15, f">15 significant digits in {attr}={val!r}")
                elif elem.tag == "tag":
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
            def iter_features(self) -> Iterator[dict]:
                yield from synthetic_geojson["features"]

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

    def test_provider_streams_sources_and_skips_unused_features(self):
        """Verify SquadratsGeoJsonProvider streams Path, str, binary, and text inputs and skips unused features."""
        payload = json.dumps({
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [[18.0, 54.0], [18.1, 54.0], [18.1, 54.1], [18.0, 54.1], [18.0, 54.0]]
                        ],
                    },
                    "properties": {"name": "squadrats-outline"},
                },
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [[18.5, 54.3], [18.6, 54.3], [18.6, 54.4], [18.5, 54.4], [18.5, 54.3]]
                        ],
                    },
                    "properties": {"name": "ubersquadrat"},
                },
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [[18.2, 54.2], [18.3, 54.2], [18.3, 54.3], [18.2, 54.3], [18.2, 54.2]]
                        ],
                    },
                    "properties": {"name": "backyardinhos"},
                },
            ],
        })

        with tempfile.TemporaryDirectory(prefix="test-visited-sources-") as tmp_dir:
            geojson_path = Path(tmp_dir) / "sample.geojson"
            geojson_path.write_text(payload, encoding="utf-8")

            sources = [
                geojson_path,
                str(geojson_path),
                io.BytesIO(payload.encode("utf-8")),
                io.StringIO(payload),
            ]
            for source in sources:
                xml_str = GeoJSONOSMProducer(
                    provider=SquadratsGeoJsonProvider(source=source)
                ).to_string()
                root = ET.fromstring(xml_str)
                ways = root.findall("way")
                self.assertEqual(len(ways), 1)
                tags = {t.attrib["k"]: t.attrib["v"] for t in ways[0].findall("tag")}
                self.assertEqual(tags, {"name": "ubersquadrat"})

        with self.assertRaises(TypeError):
            list(SquadratsGeoJsonProvider(source=12345).iter_features())  # type: ignore[arg-type]


class TestVisitedSquadratsCLI(unittest.TestCase):
    def test_parse_args_accepts_user_id_and_geojson(self):
        with mock.patch("sys.argv", ["visited", "-u", "user123", "-o", "out.img"]):
            args = parse_args()
            self.assertEqual(args.user_id, "user123")
            self.assertIsNone(args.geojson)
            self.assertEqual(args.output, "out.img")

        with mock.patch("sys.argv", ["visited", "-g", "input.geojson", "-o", "out.img"]):
            args = parse_args()
            self.assertIsNone(args.user_id)
            self.assertEqual(args.geojson, Path("input.geojson"))
            self.assertEqual(args.output, "out.img")

    def test_parse_args_rejects_kml(self):
        for flag in ("-k", "--kml"):
            with self.subTest(flag=flag):
                with mock.patch("sys.argv", ["visited", flag, "input.kml", "-o", "out.img"]):
                    with self.assertRaises(SystemExit) as ctx:
                        parse_args()
                    self.assertNotEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
