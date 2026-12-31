"""Classes and methods to work with OSM data
"""
import io
import itertools
import os
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import IO, Protocol, Self
from xml.sax.saxutils import quoteattr

from squadrats2garmin.common.timer import timeit

# all squadratinhos
# 4^17 = 17 179 869 184
WAY_BASE_ID = 100000000000

# 8 decimal places (~1.1 mm at the equator) is ~33x finer than mkgmap's 30-bit
# internal Coord step (360° / 2^30 ≈ 3.35e-7°) and keeps all valid coordinates
# within <= 11 significant digits, staying well below OpenJDK's 15-digit
# Double.parseDouble fast-path limit (avoiding FDBigInteger fallback).
COORD_DECIMAL_PLACES = 8
_COORD_FORMAT = f".{COORD_DECIMAL_PLACES}f"

type Tags = dict[str, str]
type Point = tuple[float, ...]
type OSMOutput = Path | str | os.PathLike[str] | IO[str]


def format_coord(value: float) -> str:
    """Format a latitude or longitude coordinate for OSM XML serialization."""
    formatted = format(value, _COORD_FORMAT).rstrip("0").rstrip(".")
    return "0" if formatted == "-0" else formatted


class OSMXMLWriter:
    """Streaming writer for OSM 0.6 XML documents."""

    def __init__(self, stream: IO[str]) -> None:
        self._stream = stream

    def __enter__(self) -> Self:
        self._stream.write("<?xml version='1.0' encoding='utf-8'?>\n")
        self._stream.write("<osm version='0.6' generator='Squadrats2Garmin'>\n")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if exc_type is None:
            self._stream.write("</osm>\n")

    @staticmethod
    def _format_tags(tags: Tags | None) -> str:
        if not tags:
            return ""
        return "".join(
            f"<tag k={quoteattr(str(k))} v={quoteattr(str(v))}/>"
            for k, v in tags.items()
        )

    def write_node(self, element_id: int, geom: Point, tags: Tags | None = None) -> None:
        lon = format_coord(geom[0])
        lat = format_coord(geom[1])
        if not tags:
            self._stream.write(
                f'<node id="{element_id}" lon="{lon}" lat="{lat}"/>\n'
            )
            return
        self._stream.write(
            f'<node id="{element_id}" lon="{lon}" lat="{lat}">'
            f"{self._format_tags(tags)}</node>\n"
        )

    def write_way(
        self,
        element_id: int,
        refs: Iterable[int],
        tags: Tags | None = None,
    ) -> None:
        tags_xml = self._format_tags(tags)
        refs_xml = "".join(f'<nd ref="{ref}"/>' for ref in refs)
        self._stream.write(f'<way id="{element_id}">{tags_xml}{refs_xml}</way>\n')

    def write_multipolygon(
        self,
        element_id: int,
        outer_rings: Iterable[int],
        inner_rings: Iterable[int] | None = None,
        tags: Tags | None = None,
    ) -> None:
        merged_tags = {'type': 'multipolygon'} | (tags or {})
        tags_xml = self._format_tags(merged_tags)
        outer_xml = "".join(
            f'<member type="way" ref="{way_id}" role="outer"/>'
            for way_id in outer_rings
        )
        inner_xml = "".join(
            f'<member type="way" ref="{way_id}" role="inner"/>'
            for way_id in (inner_rings or ())
        )
        self._stream.write(
            f'<relation id="{element_id}">{tags_xml}{outer_xml}{inner_xml}</relation>\n'
        )


class OSMProducer(Protocol):
    def to_file(self, file: OSMOutput) -> None:
        ...

    def to_string(self) -> str:
        ...


class AbstractOSMProducer(ABC, OSMProducer):
    """Abstract streaming OSM producer class"""

    def __init__(self):
        self.__id_generator: Iterator[int] = itertools.count(start=1)

    def _reset_ids(self) -> None:
        self.__id_generator = itertools.count(start=1)

    def _next_id(self) -> int:
        return next(self.__id_generator)

    @abstractmethod
    def _write_elements(self, writer: OSMXMLWriter) -> None:
        """Stream all OSM elements into ``writer``."""

    def to_file(self, file: OSMOutput) -> None:
        self._reset_ids()
        with timeit(msg=f"Writing {file}"):
            if isinstance(file, (str, os.PathLike)):
                with Path(file).open("w", encoding="utf-8") as stream:
                    with OSMXMLWriter(stream) as writer:
                        self._write_elements(writer)
            else:
                with OSMXMLWriter(file) as writer:
                    self._write_elements(writer)

    def to_string(self) -> str:
        with timeit(msg="Generate OSM as string"):
            buf = io.StringIO()
            self.to_file(buf)
            return buf.getvalue()


class OSMElement(ABC):
    """Abstract class representing an OSM element"""

    def __init__(self, name: str, element_id: int, tags: Tags | None = None):
        self._name = name
        self._element_id = element_id
        self._tags = tags if tags else {}

    def __hash__(self) -> int:
        return hash((self.name, self.element_id))

    def __eq__(self, __o: object) -> bool:
        if isinstance(__o, OSMElement):
            return self.name == __o.name and self.element_id == __o.element_id
        return NotImplemented

    @property
    def name(self) -> str:
        """Element name"""
        return self._name

    @property
    def element_id(self) -> int:
        """Element ID"""
        return self._element_id

    @property
    def tags(self) -> Tags:
        """Element tags"""
        return self._tags

    def get_element_attributes(self):
        return {
            'id': str(self.element_id),
        }

    def to_xml(self) -> ET.Element:
        """Generate XML representation of Element
        """
        node = ET.Element(self.name, self.get_element_attributes())
        node.extend(ET.Element('tag', {'k': k, 'v': str(v)}) for k, v in self.tags.items())

        return node


class Node(OSMElement):
    """
    Representation of an OSM Node entity

    See https://wiki.openstreetmap.org/wiki/Node

    Attributes
    ----------
    TAG : str
        XML element tag
    _geom : Point2D
        [0] is longitude, [1] is latitude
    """

    TAG: str = 'node'

    def __init__(self, node_id: int, geom: Point, tags: Tags | None = None) -> None:
        super().__init__(name=self.TAG, element_id=node_id, tags=tags)
        self._geom: Point = geom

    def __repr__(self) -> str:
        """String representation of the Node object
        """
        return f'Node(node_id={self.element_id}, lat={self.lat}, lon {self.lon})'

    @property
    def lon(self):
        return self._geom[0]

    @property
    def lat(self):
        return self._geom[1]

    def get_element_attributes(self) -> dict:
        return super().get_element_attributes() | {
            'lat': format_coord(self.lat),
            'lon': format_coord(self.lon)
        }


class Way(OSMElement):
    """
    Representation of an OSM Way entity.

    See https://wiki.openstreetmap.org/wiki/Way

    Attributes
    ----------
    TAG : str
        XML element tag
    _refs : list[int]
        node references
    """

    TAG: str = 'way'

    def __init__(self, way_id: int, refs: list[int] | None = None, nodes: list[Node] | None = None,
                 tags: Tags | None = None) -> None:
        super().__init__(name=self.TAG, element_id=way_id, tags=tags)
        if refs:
            self._refs = refs
        elif nodes:
            self.nodes = nodes
            self._refs = [node.element_id for node in nodes]
        else:
            raise ValueError

    def to_xml(self) -> ET.Element:
        """Generate XML representation of Way object
        """
        way = super().to_xml()
        way.extend(ET.Element('nd', {'ref': str(ref)}) for ref in self._refs)

        return way


class MultiPolygon(OSMElement):
    """Representation of an OSM MultiPolygon Relation entity
    See https://wiki.openstreetmap.org/wiki/Relation:multipolygon
    """

    outer_rings: list[Way]
    """List of outer rings"""

    inner_rings: list[Way]
    """List of inner rings"""

    def __init__(self, relation_id: int, outer_rings: list[Way], inner_rings: list[Way] | None = None,
                 tags: Tags | None = None) -> None:
        if not tags:
            tags = {}
        tags = {'type': 'multipolygon'} | tags
        super().__init__(name='relation', element_id=relation_id, tags=tags)
        self.outer_rings = outer_rings
        self.inner_rings = inner_rings if inner_rings else []

    def add_outer(self, way: Way) -> None:
        self.outer_rings.append(way)

    def add_inner(self, way: Way) -> None:
        self.inner_rings.append(way)

    def to_xml(self):
        """Generate XML representation of MultiPolygon object
        """
        relation = super().to_xml()

        # add members
        relation.extend(
            ET.Element('member', {
                'type': 'way',
                'ref': str(way.element_id),
                'role': 'outer'
            }) for way in self.outer_rings
        )
        relation.extend(
            ET.Element('member', {
                'type': 'way',
                'ref': str(way.element_id),
                'role': 'inner'
            }) for way in self.inner_rings
        )

        return relation


def element_to_xml(name: str, attrs: dict, tags: Tags | None = None) -> ET.Element:
    element = ET.Element(name, attrs)
    element.extend(ET.Element('tag', {'k': k, 'v': str(v)}) for k, v in (tags.items() if tags else {}))

    return element


def node_to_xml(element_id: int, geom: Point, tags: Tags | None = None) -> ET.Element:
    return element_to_xml(
        name=Node.TAG,
        attrs={
            'id': str(element_id),
            'lon': format_coord(geom[0]),
            'lat': format_coord(geom[1]),
        },
        tags=tags
    )


def way_to_xml(
        element_id: int,
        refs: list[int],
        tags: Tags | None = None) -> ET.Element:
    way: ET.Element = element_to_xml(Way.TAG, {'id': str(element_id)}, tags=tags)
    way.extend(ET.Element('nd', {'ref': str(ref)}) for ref in refs)

    return way


def multipolygon_to_xml(
        element_id: int,
        outer_rings: list[int],
        inner_rings: list[int] | None = None,
        tags: Tags | None = None) -> ET.Element:
    tags = {'type': 'multipolygon'} | (tags or {})

    relation = element_to_xml('relation', {'id': str(element_id)}, tags=tags)
    relation.extend(
        ET.Element('member', {
            'type': 'way',
            'ref': str(way_id),
            'role': 'outer'
        }) for way_id in outer_rings
    )
    relation.extend(
        ET.Element('member', {
            'type': 'way',
            'ref': str(way_id),
            'role': 'inner'
        }) for way_id in (inner_rings or ())
    )

    return relation
