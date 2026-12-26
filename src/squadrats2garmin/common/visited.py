import io
import itertools
import logging
from collections import defaultdict
from collections.abc import Iterator, Sequence
from functools import singledispatchmethod
from pathlib import Path
from typing import IO, Protocol

import ijson
import shapely
from shapely import LinearRing, Polygon
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from squadrats2garmin.common.osm import AbstractOSMProducer, OSMProducer, OSMXMLWriter, Tags
from squadrats2garmin.common.squadrats import SquadratsClient
from squadrats2garmin.common.tile import Zoom, ZOOM_SQUADRATS, ZOOM_SQUADRATINHOS
from squadrats2garmin.common.timer import timeit

logger = logging.getLogger(__name__)


class _TextToBytesReader:
    """Adapts an ``io.TextIOBase`` stream to a UTF-8 byte reader for ``ijson``."""

    def __init__(self, text_stream: io.TextIOBase) -> None:
        self._stream = text_stream

    def read(self, size: int = -1) -> bytes:
        return self._stream.read(size).encode("utf-8")


class GeoJSONProvider(Protocol):
    def iter_features(self) -> Iterator[dict]:
        ...


class SquadratsTrophiesProvider(GeoJSONProvider):
    def __init__(self, user_id: str) -> None:
        self.__user_id: str = user_id
        self.__client = SquadratsClient()

    def iter_features(self) -> Iterator[dict]:
        """GeoJSONProvider protocol"""
        logger.info("Fetching Squadrats data")
        with self.__client.get_trophies(user_id=self.__user_id, stream=True) as response:
            response.raw.decode_content = True
            yield from ijson.items(response.raw, "features.item", use_float=True)


class SquadratsGeoJsonProvider(GeoJSONProvider):
    _DEFAULT_CHUNK_SIZE = 64 * 1024

    def __init__(
        self,
        source: str | Path | IO[bytes] | IO[str] | io.BufferedIOBase | io.RawIOBase | io.TextIOBase,
        chunk_size: int = _DEFAULT_CHUNK_SIZE,
    ) -> None:
        self.__source = source
        self.__chunk_size = chunk_size

    def iter_features(self) -> Iterator[dict]:
        """GeoJSONProvider protocol"""
        yield from self._iter_from(self.__source)

    @singledispatchmethod
    def _iter_from(self, source) -> Iterator[dict]:
        raise TypeError(f"Unsupported GeoJSON source type: {type(source)}")

    @_iter_from.register
    def _(self, source: str | Path) -> Iterator[dict]:
        path = Path(source)
        logger.info("Streaming GeoJSON data from %s", path)
        with path.open("rb", buffering=self.__chunk_size) as f:
            yield from ijson.items(f, "features.item", use_float=True, buf_size=self.__chunk_size)

    @_iter_from.register
    def _(self, source: io.BufferedIOBase | io.RawIOBase) -> Iterator[dict]:
        logger.debug("Streaming GeoJSON data from binary stream")
        yield from ijson.items(source, "features.item", use_float=True, buf_size=self.__chunk_size)

    @_iter_from.register
    def _(self, source: io.TextIOBase) -> Iterator[dict]:
        logger.debug("Streaming GeoJSON data from text stream")
        yield from ijson.items(
            _TextToBytesReader(source),
            "features.item",
            use_float=True,
            buf_size=self.__chunk_size,
        )

    @_iter_from.register
    def _(self, source: IO) -> Iterator[dict]:
        logger.debug("Streaming GeoJSON data from stream")
        yield from ijson.items(source, "features.item", use_float=True, buf_size=self.__chunk_size)


class GeoJSONOSMProducer(AbstractOSMProducer, OSMProducer):
    """Convert Squadrats' GeoJSON to OSM"""

    # Map from GeoJSON feature name to zoom level for scanline center-point generation
    __FEATURE_ZOOM: dict[str, Zoom] = {
        'squadrats': ZOOM_SQUADRATS,
        'squadratinhos': ZOOM_SQUADRATINHOS,
    }
    __GEOJSON_FEATURES: list[str] = ['squadrats', 'squadratinhos', 'ubersquadrat', 'ubersquadratinho']

    def __init__(self, provider: GeoJSONProvider):
        super().__init__()
        self.__provider = provider

    def _write_elements(self, writer: OSMXMLWriter) -> None:
        """Stream GeoJSON features directly into ``writer`` as OSM XML."""
        for feature in self.__provider.iter_features():
            feature_name = feature['properties']['name']
            is_geometry_feature = feature_name in self.__GEOJSON_FEATURES
            is_center_feature = feature_name in self.__FEATURE_ZOOM
            if not is_geometry_feature and not is_center_feature:
                continue

            if is_geometry_feature:
                with timeit(msg=f"Processing {feature_name}"):
                    self.__shape_to_osm(
                        geom=shapely.orient_polygons(shape(feature)),
                        writer=writer,
                        tags={'name': feature_name},
                    )

            # Emit center-point nodes for visited squadrats/squadratinhos
            if is_center_feature:
                zoom = self.__FEATURE_ZOOM[feature_name]
                center_tags = {'grid_center': str(zoom.zoom)}
                with timeit(msg=f"Generating center points for {feature_name}"):
                    count = 0
                    for tile in self.__scanline_tiles(feature['geometry']['coordinates'], zoom):
                        writer.write_node(
                            element_id=self._next_id(),
                            geom=zoom.to_center_point(tile),
                            tags=center_tags,
                        )
                        count += 1
                    logger.debug("Generated %d center points for %s", count, feature_name)

    def __parse_linear_ring(
        self,
        ring: LinearRing,
        writer: OSMXMLWriter,
        tags: Tags | None = None,
    ) -> int:
        """Stream LinearRing nodes and way into ``writer``."""
        # first and last node are the same and this needs to be the same object in OSM file
        coords = ring.coords
        node_ids: list[int] = []

        for point in itertools.islice(coords, 0, len(coords) - 1):
            node_id = self._next_id()
            node_ids.append(node_id)
            writer.write_node(element_id=node_id, geom=point)

        node_ids.append(node_ids[0])

        way_id = self._next_id()
        writer.write_way(element_id=way_id, refs=node_ids, tags=tags)
        return way_id

    def __parse_multipolygon(
        self,
        polygons: Sequence[Polygon],
        writer: OSMXMLWriter,
        tags: Tags | None = None,
    ) -> None:
        for poly in polygons:
            self.__parse_linear_ring(ring=poly.exterior, writer=writer, tags=tags)
            for inner_ring in poly.interiors:
                self.__parse_linear_ring(ring=inner_ring, writer=writer, tags=tags)

    def __shape_to_osm(self, geom: BaseGeometry, writer: OSMXMLWriter, tags: Tags) -> None:
        """Write shape to OSM XML"""
        match geom.geom_type:
            case 'MultiPolygon':
                self.__parse_multipolygon(polygons=geom.geoms, writer=writer, tags=tags)
            case 'Polygon':
                self.__parse_multipolygon(polygons=[geom], writer=writer, tags=tags)

    @staticmethod
    def __scanline_tiles(geojson_coordinates: list, zoom: Zoom) -> Iterator[tuple[int, int]]:
        """Enumerate every individual tile (x, y) covered by a MultiPolygon outline.

        The GeoJSON outline consists of strictly orthogonal segments whose vertices
        lie exactly on tile boundaries.  We convert each vertex to integer tile
        coordinates (using round() to avoid float truncation), collect all vertical
        edges, and apply the even-odd scanline rule to recover the filled tiles.

        Yields (x, y) for every visited tile.
        """
        vertical_edges_by_y: dict[int, list[int]] = defaultdict(list)

        def _process_ring(ring: list[list[float]]) -> None:
            tile_coords = [(zoom.x_round(lon), zoom.y_round(lat)) for lon, lat in ring]
            for (x1, y1), (x2, y2) in zip(tile_coords, tile_coords[1:]):
                if x1 == x2:  # vertical segment
                    y_lo, y_hi = min(y1, y2), max(y1, y2)
                    for y in range(y_lo, y_hi):
                        vertical_edges_by_y[y].append(x1)

        # MultiPolygon: list of polygons, each polygon is a list of rings
        for polygon in geojson_coordinates:
            for ring in polygon:
                _process_ring(ring)

        for y in sorted(vertical_edges_by_y):
            xs = sorted(vertical_edges_by_y[y])
            for i in range(0, len(xs), 2):
                for x in range(xs[i], xs[i + 1]):
                    yield x, y