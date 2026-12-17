import json
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import alberta_inspections as ab
from west_central import alberta_records
from test_west_central import ab_row, csv_bytes

PERIOD = date(2026, 9, 30)


class AlbertaHistoryTests(unittest.TestCase):
    def test_program_days_preserve_every_source_row(self):
        first = ab_row(Inspection_Date='45900', Non_Compliance='A, B', Enforcement_Action='ORDER',
                       Remedy_Date='2026-10-31')
        second = dict(first, Inspection_Reason='ANOTHER REASON')
        undated = ab_row(Program_ID_hash='b'*32, Inspection_Date='-', Inspection_Reason='null',
                         Non_Compliance='null', Enforcement_Action='null', Remedy_Date='-')
        rows, detail = alberta_records(csv_bytes([first, second, first, undated]), PERIOD)
        self.assertEqual(len(rows), 2)
        self.assertEqual(detail['source_rows'], 4)
        self.assertEqual(detail['inspections']['program_dates'], 1)
        self.assertEqual(detail['inspections']['finding_rows'], 3)
        self.assertEqual(detail['inspections']['undated_rows'], 1)
        self.assertEqual(detail['inspections']['start'], '2025-04-01')
        self.assertEqual(rows[0]['ab_history'][0], ['2025-08-31', 'New licence', 'A, B', 'ORDER', '2026-10-31'])
        self.assertEqual(rows[1]['ab_history'], [['']*5])
        self.assertIsNone(rows[0]['ab_prior'])

    def test_fail_closed_on_missing_column_or_invalid_observation(self):
        data = csv_bytes([ab_row(Inspection_Date='2026-02-01')])
        with self.assertRaisesRegex(ValueError, 'headers'):
            alberta_records(data.replace(b'Non_Compliance', b'Compliance'), PERIOD)
        for issue in [{'Inspection_Date':d} for d in ('-', '2025-03-31', '2026-10-01', '0', '2026-02-29')] + [
                {'Inspection_Date':'2026-02-10', 'Enforcement_Action':'ORDER'},
                {'Inspection_Date':'2026-02-10', 'Non_Compliance':'Finding', 'Remedy_Date':'2026-02-09'}]:
            with self.subTest(issue=issue), self.assertRaises(ValueError):
                alberta_records(csv_bytes([ab_row(**issue)]), PERIOD)

    def test_verified_capacity_requires_unique_unchanged_identity(self):
        index = ab.load_index()
        self.assertEqual(sum(v is None for v in index.values()), 3)
        row = dict(id='ab-01736d786663244817da8e5f6710f421', name='Summit Kids - Doyle',
                   address='8887 SCURFIELD DRIVE NW, CALGARY, AB, T3L1H6')
        self.assertEqual(ab.earlier(row, index), 65)
        for issue in ({'id':'ab-'+'a'*32}, {'address':'Another street'}, {'name':'Different centre'}):
            self.assertIsNone(ab.earlier(row | issue, index))
        self.assertIsNone(ab.earlier(row, {row['id'][3:]:None}))
        with self.assertRaisesRegex(ValueError, 'changed'):
            ab.build_index(b'changed')

    def test_capture_reconciles_and_rejects_swapped_histories_and_declines(self):
        capture = json.loads((ROOT / 'web/data/latest.json').read_text())
        capture['sources'] = [s for s in capture['sources'] if s['id'] == 'ab']
        capture['facilities'] = [r for r in capture['facilities'] if r['source'] == 'ab']
        ab.validate(capture)
        source = capture['sources'][0]
        with self.assertRaisesRegex(ValueError, 'shrinking'):
            ab.validate(capture, {'sources':[dict(source, inspections=dict(source['inspections'], finding_rows=999999))]})
        a = capture['facilities'][0]
        b = next(r for r in capture['facilities'] if r['ab_history'] != a['ab_history'])
        a['ab_history'], b['ab_history'] = b['ab_history'], a['ab_history']
        with self.assertRaisesRegex(ValueError, 'reconcile'):
            ab.validate(capture)
