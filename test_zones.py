import unittest

import management as mg


class Zones(unittest.TestCase):
    def test_friendly_current_zone_and_exact_save_values(self):
        page = """TIMEZONEMAP = [
        {"index":"2.43","name":"(UTC-3)巴西利亚","timezone":"BRT+3BRT,M11.1.0/0,M2.3.0/0"},
        {"index":"2.78","name":"(UTC+5:45)加德满都","timezone":"<+0545>-5:45"}]"""
        options = mg.zones(page)
        current = mg.current_zone({"index": "2.43", "timezone": "<-03>3"})
        self.assertEqual(current, "Brasília, São Paulo (UTC-03:00)")
        self.assertEqual(options[current], ("2.43", "BRT+3BRT,M11.1.0/0,M2.3.0/0"))
        self.assertEqual(options["Kathmandu (UTC+05:45)"], ("2.78", "<+0545>-5:45"))

    def test_names_are_unique_even_when_rules_match(self):
        self.assertEqual(len({mg.zone_label(f"2.{i}") for i in range(1, 112)}), 111)
        self.assertNotIn("Brasília", mg.zone_label("2.43", "UTC+4"))
        self.assertEqual(
            mg.zone_label("3.1", "UTC-9:30"), "Router option 3.1 (UTC-09:30)"
        )
