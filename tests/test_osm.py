import io
import unittest
import xml.etree.ElementTree as ET

from squadrats2garmin.common.osm import (
    COORD_DECIMAL_PLACES,
    Node,
    OSMXMLWriter,
    format_coord,
    node_to_xml,
)


class TestFormatCoord(unittest.TestCase):
    def test_typical_coordinates(self):
        self.assertEqual(format_coord(54.3), '54.3')
        self.assertEqual(format_coord(18.5), '18.5')
        self.assertEqual(format_coord(51.507351), '51.507351')
        self.assertEqual(format_coord(-0.127758), '-0.127758')

    def test_high_precision_16_17_digit_floats(self):
        self.assertEqual(format_coord(65.81628203985206), '65.81628204')
        self.assertEqual(format_coord(-18.050537109375), '-18.05053711')

    def test_negative_values(self):
        self.assertEqual(format_coord(-12.345678901), '-12.3456789')
        self.assertEqual(format_coord(-45.0), '-45')
        self.assertEqual(format_coord(-10.20000000), '-10.2')

    def test_integers_and_trailing_zeros(self):
        self.assertEqual(format_coord(0), '0')
        self.assertEqual(format_coord(10), '10')
        self.assertEqual(format_coord(-10), '-10')
        self.assertEqual(format_coord(45.00000000), '45')
        self.assertEqual(format_coord(45.10000000), '45.1')
        self.assertEqual(format_coord(12.34000000), '12.34')

    def test_values_very_close_to_zero(self):
        self.assertEqual(format_coord(0.0), '0')
        self.assertEqual(format_coord(-0.0), '0')
        self.assertEqual(format_coord(1e-12), '0')
        self.assertEqual(format_coord(-1e-12), '0')
        self.assertEqual(format_coord(1e-9), '0')
        self.assertEqual(format_coord(-1e-9), '0')
        self.assertEqual(format_coord(1e-8), '0.00000001')
        self.assertEqual(format_coord(-1e-8), '-0.00000001')
        for val in (1e-8, -1e-8, 1e-12, -1e-12):
            formatted = format_coord(val)
            self.assertNotIn('e', formatted)
            self.assertNotIn('E', formatted)

    def test_latitude_and_longitude_boundaries(self):
        self.assertEqual(format_coord(90.0), '90')
        self.assertEqual(format_coord(-90.0), '-90')
        self.assertEqual(format_coord(180.0), '180')
        self.assertEqual(format_coord(-180.0), '-180')
        self.assertEqual(format_coord(89.999999999), '90')
        self.assertEqual(format_coord(-89.999999999), '-90')
        self.assertEqual(format_coord(179.999999999), '180')
        self.assertEqual(format_coord(-179.999999999), '-180')

    def test_precision_constant(self):
        self.assertEqual(COORD_DECIMAL_PLACES, 8)


class TestNode(unittest.TestCase):
    def test_node_to_xml(self):
        """Test building an XML element for simple Node"""
        node = Node(node_id=-1, geom=(56.78, 12.34))
        elem = node.to_xml()

        self.assertDictEqual(elem.attrib, {'id': '-1', 'lat': '12.34', 'lon': '56.78'})

    def test_node_with_tags_to_xml(self):
        """Test building an XML element for Node with tags"""
        node = Node(node_id=-1, geom=(56.78, 12.34), tags={'k1': 'v1', 'k2': 'v2'})
        elem = node.to_xml()

        self.assertDictEqual(elem.attrib, {'id': '-1', 'lat': '12.34', 'lon': '56.78'})
        self.assertEqual(len(elem), 2)
        self.assertEqual(elem[0].tag, 'tag')
        self.assertDictEqual(elem[0].attrib, {'k': 'k1', 'v': 'v1'})
        self.assertEqual(elem[1].tag, 'tag')
        self.assertDictEqual(elem[1].attrib, {'k': 'k2', 'v': 'v2'})

    def test_node_and_node_to_xml_format_coordinates(self):
        geom = (-18.050537109375, 65.81628203985206)
        expected = {'id': '7', 'lon': '-18.05053711', 'lat': '65.81628204'}

        self.assertDictEqual(Node(node_id=7, geom=geom).to_xml().attrib, expected)
        self.assertDictEqual(node_to_xml(element_id=7, geom=geom).attrib, expected)

        edge_geom = (-1e-12, 45.10000000)
        expected_edge = {'id': '8', 'lon': '0', 'lat': '45.1'}
        self.assertDictEqual(Node(node_id=8, geom=edge_geom).to_xml().attrib, expected_edge)
        self.assertDictEqual(node_to_xml(element_id=8, geom=edge_geom).attrib, expected_edge)


class TestOSMXMLWriter(unittest.TestCase):
    def test_writes_nodes_ways_and_multipolygon(self):
        buf = io.StringIO()
        with OSMXMLWriter(buf) as writer:
            writer.write_node(1, (18.5, 54.3))
            writer.write_node(2, (18.6, 54.4), tags={'name': 'A & "B" <C>', 'grid_center': '14'})
            writer.write_way(10, [1, 2, 1], tags={'name': 'squadrats'})
            writer.write_multipolygon(20, outer_rings=[10], inner_rings=[11], tags={'name': 'squadrats'})

        root = ET.fromstring(buf.getvalue())
        self.assertEqual(root.tag, 'osm')
        self.assertEqual(root.attrib.get('version'), '0.6')
        self.assertEqual(len(root), 4)

        node1, node2, way, rel = list(root)
        self.assertEqual(node1.tag, 'node')
        self.assertEqual(node1.attrib, {'id': '1', 'lon': '18.5', 'lat': '54.3'})
        self.assertEqual(len(node1), 0)

        self.assertEqual(node2.tag, 'node')
        self.assertEqual([t.attrib for t in node2], [
            {'k': 'name', 'v': 'A & "B" <C>'},
            {'k': 'grid_center', 'v': '14'},
        ])

        self.assertEqual(way.tag, 'way')
        self.assertEqual(way.attrib, {'id': '10'})
        self.assertEqual([c.tag for c in way], ['tag', 'nd', 'nd', 'nd'])
        self.assertEqual([c.attrib for c in way[1:]], [{'ref': '1'}, {'ref': '2'}, {'ref': '1'}])

        self.assertEqual(rel.tag, 'relation')
        self.assertEqual(rel.attrib, {'id': '20'})
        tags = {c.attrib['k']: c.attrib['v'] for c in rel if c.tag == 'tag'}
        members = [c.attrib for c in rel if c.tag == 'member']
        self.assertEqual(tags, {'type': 'multipolygon', 'name': 'squadrats'})
        self.assertEqual(members, [
            {'type': 'way', 'ref': '10', 'role': 'outer'},
            {'type': 'way', 'ref': '11', 'role': 'inner'},
        ])

    def test_does_not_close_osm_tag_on_exception(self):
        buf = io.StringIO()
        with self.assertRaises(RuntimeError):
            with OSMXMLWriter(buf) as writer:
                writer.write_node(1, (18.5, 54.3))
                raise RuntimeError("boom")

        self.assertNotIn("</osm>", buf.getvalue())

    def test_write_node_formats_coordinates(self):
        buf = io.StringIO()
        with OSMXMLWriter(buf) as writer:
            writer.write_node(1, (-18.050537109375, 65.81628203985206))
            writer.write_node(2, (-1e-12, 45.10000000), tags={'grid_center': '17'})

        root = ET.fromstring(buf.getvalue())
        node1, node2 = list(root)
        self.assertEqual(node1.attrib, {'id': '1', 'lon': '-18.05053711', 'lat': '65.81628204'})
        self.assertEqual(node2.attrib, {'id': '2', 'lon': '0', 'lat': '45.1'})


if __name__ == '__main__':
    unittest.main()