import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from xml.etree import ElementTree

import traffic


class Chart(unittest.TestCase):
    def test_empty_and_invalid(self):
        rows = traffic.series([(None, 0, 0), (0, -1, 2), (1, 0, float("nan"))])
        self.assertEqual(rows, [])
        self.assertIn("Waiting", traffic.svg(rows))

    def test_timestamp_scale(self):
        rows = traffic.series([(11, 0, 0), (1, 0, 0), (3, 1, 0), (3, 125000, 250000)])
        self.assertEqual(len(rows), 3)
        ceiling, ticks, paths = traffic.layout(rows)
        self.assertEqual(ceiling, 2)
        self.assertEqual(paths[0][3][1], (0.2, 0.5))
        self.assertEqual(paths[1][3][1], (0.2, 0))
        self.assertEqual(len(ticks), 3)
        self.assertIn("Mbps", paths[1][2])

    def test_svg(self):
        ui = Mock()
        traffic.render(SimpleNamespace(ui=ui), "panel", [(2, 125000000, 0)])
        svg = ui.traffic.call_args.args[1]
        ElementTree.fromstring(svg)
        self.assertIn("1.00 Gbps", svg)
        self.assertIn("Upload", svg)
        self.assertIn("currentColor", svg)
        self.assertNotIn("polyline", svg)
        svg = traffic.svg(traffic.series([(0, 0, 0), (10, 0, 0)]))
        ElementTree.fromstring(svg)
        self.assertEqual(svg.count("polyline"), 2)
        self.assertIn("0.00 kbps", svg)
