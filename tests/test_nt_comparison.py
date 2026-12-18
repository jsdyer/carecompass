import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from check_nt_directory import NT_DIRECTORY, NT_LEGACY, audit, evidence, matching_review
from manitoba import ShortInventory


def example(url):
    """Three reported slots, one profile repeated on page two."""
    local = 'location' in url
    start, end = (3, 3) if 'page=' in url else (1, 2)
    names = ['/childcare-establishment/a', '/node/77'] if start == 1 else ['/node/78' if local else '/node/77']
    links = ''.join(f'<div class="views-row"><h2 class="teaser-title"><a href="{s}">Test</a></h2></div>' for s in names)
    more = ('?f%5B0%5D=location%3A1&amp;page=1' if local else '?page=1')
    pager = f'<a href="{more}" rel="next">Next</a>' if end < 3 else ''
    return f"""<div class="summary-wrapper">Displaying {start} - {end} of 3</div>
    <div class="block-facet-block--location">
    <a href="/elcc/licensed-programs?f%5B0%5D=location%3A1" data-drupal-facet-item-count="3">Town</a>
    </div>{links}{pager}""".encode()


class Review(unittest.TestCase):
    def test_counts_links_without_publishing_them(self):
        self.assertEqual(audit(example), dict(reported=3, distinct=2, locations=1, location_distinct=3, shared=2))

    def test_filters_and_pages_must_reconcile_without_following_unknown_urls(self):
        for old, new in [(b'page=1', b'page=2'), (b'3 - 3', b'2 - 3'), (b'count="3"', b'count="2"'),
                         (b'/node/77', b'https://example.org/test')]:
            with self.assertRaises(ValueError):
                audit(lambda url: example(url).replace(old, new))

    def test_evidence_is_bound_to_legacy_rows(self):
        source = {'id': 'nt', 'endpoint': NT_LEGACY}
        rows = [{'id': 'nt-1', 'name': 'Test'}]
        receipt = {'directory': NT_DIRECTORY, 'comparison': {'reported': 9}, 'baseline': evidence(source, rows)}
        with patch('check_nt_directory.RECEIPT') as path:
            path.read_text.return_value = json.dumps(receipt)
            self.assertEqual(matching_review(source, rows), {'reported': 9})
            self.assertIsNone(matching_review(source, [dict(rows[0], name='different')]))
            self.assertIsNone(matching_review(dict(source, endpoint=NT_DIRECTORY), rows))

    def test_matched_by_id_grouped_by_old_type(self):
        error = ShortInventory(2, 4, [{'id':'old', 'type':'New label'}, {'id':'new'}])
        saved = [{'id':'old', 'type':'Centre'}, {'id':'other', 'type':'Home'}]
        self.assertEqual(error.groups(saved), [{'type':'Centre', 'matched':1, 'saved':1},
                                                {'type':'Home', 'matched':0, 'saved':1}])
        self.assertEqual(error.groups([{'id':'old'}]), [])
