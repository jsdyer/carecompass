import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ontario_phones as phones
from build import publish_contacts

ROW = ("Les Petits", "10 Main Street East Unit 4 | Ottawa, ON | K1A0B1", "(613) 555-0112")
SITE = dict(name="LES PETITS", address="10 Main Street, Ottawa, ON, K1A 0B1", source="on", phone="")
DATE = "2024-01-01T00:00:00+00:00"


def page(i):
    link = '<a id="enterAppForm:nextPage">Next</a>' if i == 1 else ''
    return phones.Form(f'''<form id="enterAppForm" action="searchResults.xhtml">
        <input type="hidden" name="token" value="abc"><table>
        <tr><th aria-label="Address"></th><th aria-label="Phone"></th><th aria-label="Details"></th></tr>
        <tr><td><a onclick="enterAppForm:inspectionList:0">Centre {i}</a></td>
        <td>Operator</td><td>Age</td><td>10 Main Street<br/>Ottawa, ON<br/>K1A0B1</td>
        <td>{ROW[2]}</td><td>Details</td></tr></table><!--<span>[{i} / 2 (2)]</span>-->{link}</form>''')


class OntarioPhones(unittest.TestCase):
    def test_complete_pagination(self):
        self.assertEqual(phones.read_pages([page(1), page(2)])[0],
                         ("Centre 1", "10 Main Street | Ottawa, ON | K1A0B1", ROW[2]))
        self.assertEqual(page(1).fields["token"], "abc")
        for pages in ([], [page(1)], [page(1), page(1)], [page(2)]):
            with self.assertRaises(ValueError):
                phones.read_pages(pages)
        changed = page(2)
        changed.headers[1] = "Fax"
        with self.assertRaises(ValueError):
            phones.read_pages([page(1), changed])

    def test_one_to_one_only(self):
        def matched(rows, sites):
            return list(phones.matches(sites, phones.snapshot(rows, DATE)["phones"]))
        self.assertEqual(matched([ROW], [SITE]), [(SITE, ROW[2])])
        self.assertFalse(matched([ROW, ROW], [SITE]))
        self.assertFalse(matched([ROW], [SITE, SITE]))
        self.assertFalse(matched([(*ROW[:2], "bad")], [SITE]))
        self.assertFalse(matched([ROW], [dict(SITE, name="Other")]))
        for old, new in (("10", "11"), ("Street", "Street West"), ("Ottawa", "Toronto"), ("0B1", "0B2")):
            self.assertFalse(matched([ROW], [dict(SITE, address=SITE["address"].replace(old, new))]))

    def test_manitoba_bad_area_codes_never_create_calls(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "data"
            folder.mkdir()
            phones.save(folder / phones.FILE, {})
            rows = [dict(source="mb", phone=value, email="info@example.ca")
                    for value in ["(1204) 555-0101", "(20) 555-0102", "(20479) 555-0103"]]
            phones.save(folder / "latest.json", dict(sources=[dict(id="mb")], facilities=rows))
            publish_contacts(Path(temp))
            data = json.loads((folder / "latest.json").read_text())
            self.assertEqual([r["phone"] for r in data["facilities"]], ["(204) 555-0101", "", ""])
            self.assertTrue(all(r["email"] for r in data["facilities"]))

    def test_failed_refresh_retains_and_publishes_original_date(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "data"
            folder.mkdir()
            old = phones.snapshot([ROW], DATE)
            phones.save(folder / phones.FILE, old)
            phones.save(folder / "latest.json", dict(sources=[dict(id="on")], facilities=[SITE]))
            phones.refresh(folder, lambda: [page(1)])
            saved = json.loads((folder / phones.FILE).read_text())
            self.assertEqual(saved["phones"], old["phones"])
            self.assertIn("failed_at", saved)
            publish_contacts(Path(temp))
            data = json.loads((folder / "latest.json").read_text())
            self.assertEqual(data["facilities"][0]["phone"], ROW[2])
            self.assertEqual(data["sources"][0]["phone_checked_at"], DATE)
            self.assertIn("failed", data["sources"][0]["phone_note"])
            status = json.loads((folder / "ontario-phone-status.json").read_text())
            self.assertEqual(status["phone_checked_at"], DATE)
            self.assertEqual(status["phone_matches"], 1)
            self.assertTrue(status["phone_failed_at"])
            self.assertFalse((folder / phones.FILE).exists())
