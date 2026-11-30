import json
import re
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build import ROOT, build, metadata


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        shutil.copytree(ROOT / "web", self.root / "web")
        shutil.copyfile(ROOT / "tool.json", self.root / "tool.json")
        shutil.copyfile(ROOT / "README.md", self.root / "README.md")

    def edit(self, **changes):
        tool = json.loads((self.root / "tool.json").read_text())
        tool.update(changes)
        (self.root / "tool.json").write_text(json.dumps(tool))

    def test_build_is_scoped_to_web_and_escapes_metadata(self):
        (self.root / "private.txt").write_text("must not publish")
        self.edit(title='<img src=x onerror="bad()">')
        build(self.root)
        page = (self.root / "dist/index.html").read_text()
        self.assertIn('&lt;img', page)
        self.assertNotIn('<img', page)
        self.assertNotIn('{{', page)
        self.assertRegex(page, r'href="\./style\.css\?v=[a-f0-9]{16}"')
        self.assertFalse((self.root / "dist/private.txt").exists())
        self.assertTrue((self.root / "dist/.nojekyll").exists())

    def test_older_capture_only_lists_its_actual_datasets_and_separates_official_lookups(self):
        data = self.root / "web/data/latest.json"
        capture = json.loads(data.read_text())
        capture["sources"] = [source for source in capture["sources"] if source["id"] == "ns"]
        capture["facilities"] = [facility for facility in capture["facilities"] if facility["source"] == "ns"]
        data.write_text(json.dumps(capture))
        build(self.root)
        page = (self.root / "dist/index.html").read_text()
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page)[1])["@graph"]
        datasets = [item for item in graph if item["@type"] == "Dataset"]
        self.assertEqual(len(datasets), 1)
        self.assertEqual(datasets[0]["spatialCoverage"], "Nova Scotia, Canada")
        self.assertEqual(datasets[0]["url"], capture["sources"][0]["url"])
        self.assertEqual(datasets[0]["creator"], {"@type": "Organization", "name": "Government of Nova Scotia"})
        lookup = page.split('id="official-directories"', 1)[1].split("</details>", 1)[0]
        self.assertEqual(lookup.count('<li>'), 13)
        independent, covered = lookup.split("Confirm a listing with the province")
        self.assertIn("Nunavut", independent)
        self.assertNotIn("Nova Scotia", independent)
        self.assertIn("Nova Scotia", covered)

    def test_reporting_is_scoped_to_initialized_coolcode_tools(self):
        for owner, slug, enabled in [
            ("jsdyer", "coolcode-tool-template", False),
            ("another-owner", "my-tool", False),
            ("jsdyer", "my-tool", True),
        ]:
            with self.subTest(owner=owner, slug=slug):
                self.edit(id=slug, url=f"/{slug}/", source=f"https://github.com/{owner}/{slug}")
                build(self.root)
                page = (self.root / "dist/index.html").read_text()
                self.assertEqual('/assets/tool-metrics.js' in page, enabled)
                self.assertEqual(f'https://coolcode.ca/report/?tool={slug}' in page, enabled)
                self.assertNotIn("{{", page)

    def test_source_privacy_page_is_not_misrepresented_as_dataset_licence(self):
        build(self.root)
        page = (self.root / 'dist/index.html').read_text()
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page)[1])['@graph']
        pei = next(item for item in graph if item.get('spatialCoverage') == 'Prince Edward Island, Canada')
        self.assertEqual(pei["creator"]["name"], "Early Childhood Development Association of PEI")
        self.assertNotIn('license', pei)
        self.assertNotIn('dateModified', pei)
        guide = (self.root / 'dist/records/pe-charlottetown/index.html').read_text()
        self.assertIn('browser-reviewed capture', guide)
        self.assertIn('finding-child-care-in-pei-and-saskatchewan', guide)

    def test_url_matches_tool_id(self):
        self.edit(url="/different/")
        with self.assertRaises(ValueError): metadata(self.root)

    def test_requires_a_source_sentence_and_a_guide_note(self):
        (self.root / "README.md").write_text("# A tool")
        with self.assertRaisesRegex(ValueError, "README note"):
            metadata(self.root)
        self.edit(data_info={"mode": "local", "detail": ""})
        with self.assertRaisesRegex(ValueError, "homepage card"):
            metadata(self.root)

    def test_browser_access_is_explicit(self):
        self.edit(access="install")
        with self.assertRaisesRegex(ValueError, "immediately usable"):
            metadata(self.root)

    def test_failed_build_keeps_existing_output(self):
        build(self.root)
        existing = (self.root / "dist/index.html").read_bytes()
        self.edit(source="javascript:bad()")
        with self.assertRaises(ValueError): build(self.root)
        self.assertEqual((self.root / "dist/index.html").read_bytes(), existing)


if __name__ == "__main__": unittest.main()
