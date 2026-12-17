import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from directory_csv import directory_rows
from inventory import check_inventory
from refresh import BC_FIELDS, collect, check_bc_rows


class DirectoryCsvTests(unittest.TestCase):
    def test_quoted_comma_and_line_break_are_one_record(self):
        data = b'key,name,extra\r\n1,"Example,\nCentre",\r\n'
        self.assertEqual(list(directory_rows(data, {'key', 'name'}, 'test')),
                         [{'key': '1', 'name': 'Example,\nCentre', 'extra': ''}])

    def test_even_unused_columns_must_have_correct_width(self):
        for data in [b'key,name,extra\n1,Example\n', b'key,name,extra\n1,Example,Centre,\n',
                     b'key,name,name\n1,Example,Other\n', b'key,name\n1,"Example\n']:
            with self.subTest(data=data), self.assertRaises(ValueError):
                list(directory_rows(data, {'key', 'name'}, 'test'))


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.first = dict(source='bc', province='BC', id='bc-1', name='School', address='10 Main', city='Example')
        self.second = dict(self.first, id='bc-2', address='12 Main')
        self.detail = dict(id='bc', record_count=2, collection_method='arcgis', minimum_records=1)
        self.old = dict(sources=[self.detail], facilities=[self.first, self.second])
        self.raw = dict.fromkeys(BC_FIELDS)
        self.raw.update(FACILITY_ID='1', SEQUENCE_ID=5, OCCUPANT_NAME='School', VACANCY_IND='Unknown')

    def test_reordering_and_changing_contact_details_are_allowed(self):
        self.assertFalse(check_inventory([self.second, dict(self.first, phone='555')],
                                         self.detail, self.old))

    def test_equal_totals_with_swapped_ids_stop_and_do_not_disclose_contact_information(self):
        current = [dict(self.first, id='bc-2'), dict(self.second, id='bc-1')]
        with self.assertRaisesRegex(ValueError, 'moved between existing IDs'):
            check_inventory(current, self.detail, self.old)
        # Shared contacts cannot establish reassignment.
        check_inventory([dict(self.first, id='bc-2'), self.first], self.detail, self.old)

    def test_source_date_and_same_edition_identity_changes(self):
        for source in ('ab', 'ns', 'on', 'nb'):
            with self.subTest(source=source):
                detail = dict(self.detail, id=source, source_updated='2026-11-15')
                rows = [dict(row, source=source) for row in self.old['facilities']]
                previous = dict(sources=[detail], facilities=rows)
                changed = [rows[0], dict(rows[1], id=source+'-3')]
                with self.assertRaisesRegex(ValueError, 'same published edition'):
                    check_inventory(changed, detail, previous)
                with self.assertRaisesRegex(ValueError, 'moved backwards'):
                    check_inventory(rows, dict(detail, source_updated='2026-11-12'), previous)
                self.assertEqual(check_inventory(changed, dict(detail, source_updated='2026-11-17'),
                                                 previous), {'bc-2'})

    def test_coverage_period_precedes_file_modification_time(self):
        detail = dict(self.detail, id='ab', source_updated='2026-11-15', coverage_date='2026-09-30')
        rows = [dict(row, source='ab') for row in self.old['facilities']]
        previous = dict(sources=[detail], facilities=rows)
        with self.assertRaisesRegex(ValueError, 'coverage_date'):
            check_inventory(rows, dict(detail, coverage_date='2026-06-30', source_updated='2026-11-16'), previous)
        check_inventory(rows, dict(detail, coverage_date='2026-12-31', source_updated='2026-11-14'), previous)

    def test_counts_cannot_be_off_by_one_even_on_an_initial_run(self):
        with self.assertRaisesRegex(ValueError, 'count does not match'):
            check_inventory([self.first], self.detail, None)

    def test_new_brunswick_contact_version_is_independent(self):
        detail = dict(self.detail, id='nb', source_updated='2026-11-15', sites_source_updated='2026-11-15')
        rows = [dict(row, source='nb') for row in self.old['facilities']]
        previous = dict(sources=[detail], facilities=rows)
        with self.assertRaisesRegex(ValueError, 'NB contact'):
            check_inventory(rows, dict(detail, source_updated='2026-11-16', sites_source_updated='2026-11-14'),
                            previous)

    def test_missing_fields_unknown_encoding_and_inconsistent_ids_block_collection(self):
        check_bc_rows([self.raw])
        for changes in ({'FACILITY_ID': None}, {'FACILITY_ID': ' '}, {'SRVC_UNDER36_IND': 'maybe'},
                        {'VACANCY_LAST_UPDATE_DATE': '2026-02-30'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                check_bc_rows([dict(self.raw, **changes)])
        missing = dict(self.raw)
        del missing['OP_WEEKEND_IND']
        with self.assertRaisesRegex(ValueError, 'missing mapped fields'):
            check_bc_rows([missing])
        with self.assertRaisesRegex(ValueError, 'repeated BC facility'):
            check_bc_rows([self.raw, dict(self.raw, SEQUENCE_ID=6)])

    def test_arcgis_loss_above_minimum_requires_agreement_by_facility_id(self):
        old_second = dict(self.raw, FACILITY_ID='2', SEQUENCE_ID=6)
        replacement = dict(old_second, FACILITY_ID='3')
        with patch('refresh.collect_one', return_value=([self.first], dict(self.detail, record_count=1))):
            with patch('refresh.bc_openmaps', return_value=[self.raw, old_second]):
                with self.assertRaisesRegex(ValueError, 'differ between'):
                    collect({'sources': [self.detail]}, self.old)
            with patch('refresh.bc_openmaps', return_value=[replacement]):
                with self.assertRaisesRegex(ValueError, 'differ between'):
                    collect({'sources': [self.detail]}, self.old)
            with patch('refresh.bc_openmaps', return_value=[dict(self.raw, SEQUENCE_ID=268)]):
                self.assertEqual(collect({'sources': [self.detail]}, self.old)['facilities'], [self.first])
