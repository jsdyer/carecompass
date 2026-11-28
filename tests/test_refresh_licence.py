import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from refresh import collect, nb_source_rows


class ProvincialLicenceTests(unittest.TestCase):
    def test_missing_or_changed_licence_blocks_collection_before_rows(self):
        cases = [
            ({'id': 'bc', 'licence_metadata': 'bc'}, {'result': {'license_id': '2', 'license_title': 'Custom'}}),
            ({'id': 'bc', 'licence_metadata': 'bc'}, {'result': {}}),
            ({'id': 'ns', 'metadata': 'ns', 'endpoint': 'rows'}, {'licenseId': 'Custom'}),
            ({'id': 'nb', 'metadata': 'nb', 'endpoint': 'rows', 'minimum_records': 1}, {}),
        ]
        for source, metadata in cases:
            with self.subTest(source=source), patch('refresh.get', return_value=metadata) as fetch:
                with self.assertRaisesRegex(ValueError, 'reuse licence'):
                    collect({'sources': [source]})
                self.assertEqual(fetch.call_count, 1)

    def test_nb_rechecks_licence_on_metadata_read_after_pagination(self):
        with patch('refresh.get', side_effect=[
            {'rowsUpdatedAt': 1, 'licenseId': 'NBOGL'}, [{'count': '1'}],
            [{'portal_row_id': 'a'}], {'rowsUpdatedAt': 1, 'licenseId': 'changed'}
        ]):
            with self.assertRaisesRegex(ValueError, 'reuse licence'):
                nb_source_rows('site-rows', 'site-meta', 1)
