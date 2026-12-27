from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from shifts import licence_counts, shift_card


def source(rows):
    return {
        "base_capture_sha256": "a" * 64,
        "sources": [{
            "id": "on", "record_count": len(rows), "coverage_date": "2026-10-31",
            "resource_url": "https://data.ontario.ca/table.xlsx", "url": "https://data.ontario.ca/",
            "licence_url": "https://www.ontario.ca/terms", "licence": "Licence", "check_status": "retained",
        }],
        "facilities": rows,
    }


class ShiftTests(unittest.TestCase):
    def setUp(self):
        self.agency = dict(source="on", id="on-A", type="Home child care agency (office)",
                           operating={"overnight": True, "weekend": True})
        self.centre = dict(source="on", id="on-B", type="Child Care Centre", operating={"overnight": True})
        self.rows = [self.agency, self.centre, dict(self.centre, id="on-C", operating={}),
                     dict(self.centre, id="on-D", operating={"overnight": None, "weekend": False})]

    def test_compare_options_and_reproduce(self):
        data = source(self.rows)
        data["facilities"].append(dict(self.agency, source="bc", id="bc-A"))
        page = shift_card(data, "weekend")
        self.assertIn('data-view="weekend"><h2>', page)
        self.assertIn('data-view="overnight" hidden', page)
        self.assertIn("31 Oct 2026 · Earlier verified file", page)
        self.assertIn("4 active licences", page)
        self.assertIn("1 licence lists weekend", page)
        self.assertIn("2 licences list overnight", page)
        self.assertIn("width:50.00000%", page)
        self.assertIn("width:100.00000%", page)
        self.assertNotIn("weekend&amp;licence=centre", page)
        self.assertIn("https://data.ontario.ca/table.xlsx", page)
        self.assertIn("Program Type Desc", page)

    def test_both_requires_two_positive_options_on_the_same_licence(self):
        rows = self.rows + [
            dict(self.centre, id="on-E", operating={"weekend": True}),
            dict(self.centre, id="on-F", operating={"weekend": False, "overnight": True}),
            dict(self.centre, id="on-G", operating={"both": True}),
        ]
        self.assertEqual(licence_counts(rows, "both"), (1, {self.agency["type"]: 1}))
        page = shift_card(source(rows), "both")
        self.assertIn('data-view="both"><h2>', page)
        self.assertIn("1 of 3 overnight licences also lists weekends", page)
        self.assertIn("hours=both&amp;licence=agency#status", page)
        self.assertNotIn("hours=both&amp;licence=centre", page)
        self.assertNotIn("hours=both", shift_card(source(rows[1:]), "both"))
        self.assertIn("1 licence lists overnight and weekend care", shift_card(source([self.agency]), "both"))

    def test_extra_licence_reordered_and_older_editions(self):
        extra = dict(self.centre, id="on-E", operating={"weekend": True})
        rows = self.rows + [extra]
        self.assertEqual(licence_counts(rows[::-1], "weekend"), (2, {self.agency["type"]: 1, extra["type"]: 1}))
        self.assertIn("weekend&amp;licence=centre", shift_card(source(rows), "overnight"))
        self.assertEqual(shift_card({"sources": []}, "weekend"), "")
        no_hours = shift_card(source([dict(self.centre, operating={})]), "overnight")
        self.assertIn("0 licences list overnight", no_hours)
        self.assertNotIn("province=ON", no_hours)

    def test_duplicate_or_unknown_licences_do_not_silently_change_totals(self):
        with self.assertRaisesRegex(ValueError, "licence totals"):
            shift_card(source(self.rows + [self.agency]), "overnight")
        with self.assertRaisesRegex(ValueError, "licence types"):
            shift_card(source([dict(self.agency, type="Other")]), "overnight")
        with self.assertRaisesRegex(ValueError, "default_shift"):
            shift_card(source(self.rows), "unknown")
