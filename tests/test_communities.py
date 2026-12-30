import json
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from communities import directory_city, build_guides, display_words, listing_contacts, local_key, phone_link, place_page
from refresh import ns


class CommunityTests(unittest.TestCase):
    def test_locality_variants_and_nonmatching_neighbours(self):
        self.assertEqual(local_key(" LANGLEY, BC. "), "langley")
        self.assertEqual(local_key("Fort St. John"), "fort-st-john")
        self.assertNotEqual(local_key("Fort Langley"), "langley")

    def test_qualified_cities_in_guides_use_their_own_province(self):
        for value in ("Richmond - BC", "Richmond,BC", "Richmond B.C.", "Richmond British Columbia"):
            self.assertEqual(directory_city(value, "BC", "British Columbia"), "Richmond")
        self.assertEqual(directory_city("Toronto  Ontario", "ON", "Ontario"), "Toronto")
        self.assertEqual(directory_city("Richmond BC", "ON", "Ontario"), "Richmond BC")
        self.assertEqual(directory_city("Fort Langley", "BC", "British Columbia"), "Fort Langley")

    def test_unknown_flags_do_not_imply_an_age_group(self):
        def row(**fields):
            return ns({"facility_identifier":"10","facility_name":"Example",**fields})["ages"]
        self.assertIsNone(row(age_toddler="No")["under36"])
        self.assertIs(row(age_toddler="No",age_infant="No")["under36"],False)
        self.assertIs(row(age_toddler="No",age_infant="Yes")["infant"],True)
        self.assertIs(row(age_toddler="Yes",age_infant="No")["toddler"],True)

    def test_guides_rebuild_with_capture_and_suppress_empty_communities(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage=Path(tmp)
            (stage/"data").mkdir()
            (stage/"config.json").write_text(json.dumps({"community_guides":{"NS":{"Area":["New Town","Empty"]}}, "excluded_map_points":{"NS":[[-63,45]]}}))
            row=ns({"facility_identifier":"zz","facility_name":"A & B <Daycare>","city":"NEW TOWN","age_infant":"Yes","phone":"902-555-0111"})
            source={"id":"ns","name":"NS directory","url":"https://example.com","licence":"Licence","licence_url":"https://example.com/open"}
            row["coordinates"] = [-63,45]
            record={"sources":[source],"facilities":[row],"checked_at":"2025-10-02T12:23:06Z"}
            def render():
                (stage/"data/latest.json").write_text(json.dumps(record))
                build_guides(stage,{"url":"/carecompass/"},True)
                return (stage/"records/ns-new-town/index.html").read_text()
            page=render()
            self.assertIn("Map omitted",page)
            self.assertNotIn("mlat=45",page)
            self.assertIn("A &amp; B",page)
            self.assertIn('tel:+19025550111',page)
            self.assertIn(f'href="../../?provider={row["id"]}#status"',page)
            self.assertIn('href="#providers"',page)
            self.assertLess(page.index('id="guide-query"'), page.index('Ages and services'))
            self.assertIn('id="infant-care"',page)
            self.assertIn('community=New+Town&amp;age=infant',page)
            self.assertNotIn('empty', (stage/"sitemap.xml").read_text())
            self.assertEqual(len(ElementTree.parse(stage/"sitemap.xml").getroot()),2)
            self.assertEqual(page.count('rel="canonical"'),1)
            del row["ages"]["infant"],row["ages"]["toddler"]
            self.assertNotIn('id="infant-care"',render())

    def test_new_province_uses_its_own_coverage_and_links_without_toddler_program_claims(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            (stage / "data").mkdir()
            config = {"community_guides": {"NS": {"Halifax area": ["Halifax"]},
                                          "NB": {"Southeast": ["Dieppe", "Empty"]}}}
            source = {"id": "nb", "province_name": "New Brunswick", "name": "Licence registry",
                      "url": "https://example.ca/licences", "licence": "Open data",
                      "licence_url": "https://example.ca/terms", "sites_url": "https://example.ca/sites",
                      "sites_name": "Facility sites", "sites_source_updated": "2026-10-20"}
            row = {"id": "nb-12", "province": "NB", "name": "Garderie", "type": "Home",
                   "city": "Dieppe, NB", "phone": "", "languages": "French",
                   "ages": {"infant": True, "preschool": True, "school": False}, "programs": {}, "operating": {}}
            (stage / "config.json").write_text(json.dumps(config))
            (stage / "data/latest.json").write_text(json.dumps({
                "sources": [source], "facilities": [row], "checked_at": "2026-11-28"}))
            options = build_guides(stage, {"url": "/carecompass/"}, True)
            page = (stage / "records/nb-dieppe/index.html").read_text()
            self.assertIn("licensed places for that age group", page)
            self.assertIn("Phone not supplied", page)
            self.assertIn("community=Dieppe&amp;language=french", page)
            self.assertIn('href="https://example.ca/sites"', page)
            self.assertIn("2026-10-20", page)
            self.assertNotIn("toddler", page.lower())
            self.assertNotIn("full-day", page.lower())
            self.assertIn('data-province="NB"', options)
            self.assertNotIn("Empty", options)
            self.assertNotIn("Nova Scotia", (stage / "records/index.html").read_text())
            self.assertIn("New Brunswick", (stage / "records/index.html").read_text())
            self.assertEqual(len(ElementTree.parse(stage / "sitemap.xml").getroot()), 2)


    def test_bilingual_localities_and_contacts(self):
        self.assertEqual(local_key("Montréal, QC"), "montreal")
        self.assertEqual(local_key("Trois–Rivières"), local_key("Trois-Rivières"))
        self.assertEqual(local_key("L’Assomption"), local_key("L'Assomption"))
        self.assertNotEqual(local_key("Montréal"), local_key("Montréal-Nord"))
        self.assertEqual(display_words("YMCA CHILD CENTRE", {"CHILD": "Child", "CENTRE": "Centre"}), "YMCA Child Centre")
        self.assertEqual(display_words("KÍL'ÁW CHILD-CARE", {"CHILD": "Child"}), "KÍL'ÁW CHILD-CARE")
        self.assertEqual(phone_link("1 (418) 629-5363, poste 6"),
                         '<a href="tel:+14186295363;ext=6">(418) 629-5363 ext. 6</a>')
        self.assertEqual(phone_link("office"), "office")
        links = listing_contacts({"phone": "", "email": "info@example.ca", "coordinates": [-71.2, 46.8]})
        self.assertIn('href="mailto:info@example.ca"', links)
        self.assertIn("mlat=46.8&amp;mlon=-71.2", links)
        self.assertIn("Phone not supplied", links)
        hidden = listing_contacts({"location_withheld": True, "coordinates": [-71.2, 46.8]})
        self.assertNotIn("View map", hidden)

    def test_new_province_guides_show_the_source_specific_actions(self):
        source = {"name": "Province dataset", "url": "https://example.ca/data",
                  "licence": "Provincial licence", "licence_url": "https://example.ca/terms"}
        official = {"url": "https://example.ca/lookup"}
        base = {"id": "001", "name": "CHILD CARE", "phone": "", "address": "30 CHURCH ST, OTTAWA, ON, K1A0B1",
                "ages": {}, "programs": {}, "operating": {}}
        on = dict(base, province="ON", type="Home child care agency (office)", languages="French, English, Other",
                  programs={"full_day": True}, operating={"weekend": True})
        _, _, page = place_page("ON", "Ottawa", [on], {**source, "province_name": "Ontario"}, "2026-11-28", [],
                                {"CHILD": "Child", "CARE": "Care", "ST": "St"}, official)
        for visible in ("Home child care agency", "agency office", "Provider listings", "Child Care",
                        "Ottawa, ON, K1A 0B1", "no phone numbers", "https://example.ca/lookup", "Age groups are unavailable",
                        "language=bilingual", "program=full_day", "hours=weekend"):
            self.assertIn(visible, page)
        self.assertNotIn("tel:", page)
        self.assertNotIn("primary or alternate", page)
        _, _, page = place_page("ON", "Ottawa", [dict(on, type="Child Care Centre")],
                                {**source, "province_name": "Ontario", "phone_url": "https://example.ca/finder"},
                                "2026-11-28", [], {}, official)
        self.assertIn('href="https://example.ca/finder"', page)
        self.assertIn("primary or alternate", page)
        self.assertIn("Don’t add the two limits", page)
        _, _, page = place_page("AB", "Edmonton", [dict(base, province="AB", type="Facility-based program",
                                   phone="7805550100", programs={"preschool": True})],
                                {**source, "province_name": "Alberta"}, "2026-11-28", [], {}, official)
        self.assertIn("program=preschool", page)
        self.assertNotIn("age=preschool", page)
        self.assertIn("(780) 555-0100", page)
        _, _, page = place_page("QC", "Montréal", [dict(base, province="QC", type="Garderie", ages={"infant": True})],
                                {**source, "province_name": "Québec"}, "2026-11-28", [], {}, official)
        self.assertIn("under 18 months", page)
        self.assertIn("community=Montr%C3%A9al&amp;age=infant", page)
        self.assertIn("family home", page)
        self.assertNotIn("total number of open", page)

    def test_nl_guide_uses_exact_age_ranges_without_inventing_infant_groups(self):
        from test_newfoundland import SOURCE, centre, listing, mapped
        row = centre(mapped(), listing(), SOURCE)
        source = {**SOURCE, 'name': 'NL directory', 'province_name': 'Newfoundland and Labrador',
                  'url': SOURCE['endpoint'], 'licence': 'Government copyright permission',
                  'licence_url': SOURCE['licence_metadata']}
        _, _, page = place_page('NL', "St. John's", [row], source, '2026-11-28', [], {},
                                {'url': SOURCE['endpoint']})
        self.assertIn('Ages 2 years, 6 months to 12 years, 11 months', page)
        self.assertIn('age=under36', page)
        self.assertIn('minimum age is below 36 months', page)
        self.assertIn('details?id=10', page)
        self.assertNotIn('id="infant-care"', page)
        self.assertNotIn('age=toddler', page)
        self.assertNotIn('Private contact name', page)
