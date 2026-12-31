import io
import unittest
import xml.etree.ElementTree as ET

from squadrats2garmin.common.osm import Node, OSMXMLWriter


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


if __name__ == '__main__':
    unittest.main()