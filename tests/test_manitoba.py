import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from manitoba import collect_pages, public_record

SOURCE = {'id': 'mb', 'url': 'https://childcaresearch.gov.mb.ca/', 'minimum_records': 1}


def facility(identifier='101'):
    return {'facilityIdNumber': identifier, 'name': 'Example Centre', 'isOpen': True,
            'hideLocation': False, 'anonymizeName': False, 'facilityType': {'type': 'CENTER'},
            'facilityAddress': {'address': '123 Example Street', 'city': 'Winnipeg', 'postalCode': 'R3C 0A1'},
            'latitude': 49.9, 'longitude': -97.1, 'careTypeInfant': True, 'careTypeNursery': False,
            'careTypePreschool': True, 'careTypeSchoolAge': False,
            'languageType': {'language': 'English Only'},
            'availability': {'openWeekdays': True, 'openEvenings': True, 'openWeekends': False, 'openOvernight': False},
            'capacity': {'age0To2Vacancy': 2, 'age0To2Maximum': 8}, 'lastModifiedDate': '2026-11-01T10:00:00'}


def page(number, rows):
    return {'recordCount': 2, 'pageLength': 1, 'pageCount': 2, 'currentPage': number,
            'childCareFacilities': rows}


class ManitobaTests(unittest.TestCase):
    def test_encoded_source_text_is_readable(self):
        row = facility()
        row['name'] = 'Example &amp;amp;amp; Friends'
        self.assertEqual(public_record(row, SOURCE)['name'], 'Example & Friends')

    def test_hidden_details_cannot_enter_public_capture(self):
        row = facility()
        row.update(hideLocation=True, anonymizeName=True)
        result = public_record(row, SOURCE)
        self.assertEqual(result['name'], 'Home-based provider')
        self.assertEqual(result['postal'], 'R3C')
        self.assertEqual(result['city'], '')
        self.assertIsNone(result['coordinates'])
        self.assertNotIn('123 Example Street', str(result))
        self.assertNotIn('R3C 0A1', str(result))
        self.assertNotIn('Example Centre', str(result))
        self.assertIn('101', result['official_url'])

    def test_missing_privacy_flag_rejects_changed_schema(self):
        for key in ('hideLocation', 'anonymizeName'):
            row = facility()
            del row[key]
            with self.assertRaisesRegex(ValueError, 'display flag'):
                public_record(row, SOURCE)

    def test_source_categories_keep_exact_meanings(self):
        result = public_record(facility(), SOURCE)
        self.assertTrue(result['ages']['infant'])
        self.assertTrue(result['ages']['under36'])
        self.assertTrue(result['ages']['preschool'])
        self.assertNotIn('toddler', result['ages'])
        self.assertNotIn('late', result['operating'])
        self.assertEqual(result['languages'], 'English')
        self.assertIsNone(result['capacity'])
        self.assertIsNone(result['vacancy'])
        self.assertIsNone(result['vacancy_updated'])

    def test_all_pages_are_checked_including_extra_program(self):
        calls = []
        def fetch(number):
            calls.append(number)
            return page(number, [facility(str(number))])
        records, detail = collect_pages(SOURCE, fetch)
        self.assertEqual([r['id'] for r in records], ['mb-1', 'mb-2'])
        self.assertEqual(detail['source_record_count'], 2)
        self.assertEqual(calls, [1, 2, 1])

    def test_duplicate_or_truncated_page_preserves_failure(self):
        for rows in ([], [facility('1')]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                collect_pages(SOURCE, lambda n: page(n, [facility('1')] if n == 1 else rows))

    def test_final_inventory_change_is_rejected(self):
        calls = []
        def fetch(number):
            calls.append(number)
            return page(number, [facility('changed' if len(calls) == 3 else str(number))])
        with self.assertRaisesRegex(ValueError, 'inventory changed'):
            collect_pages(SOURCE, fetch)

    def test_closed_record_is_counted_but_excluded(self):
        closed = facility('2')
        closed['isOpen'] = False
        records, detail = collect_pages(SOURCE, lambda n: page(n, [facility('1') if n == 1 else closed]))
        self.assertEqual(len(records), 1)
        self.assertEqual(detail['closed_records_excluded'], 1)

    def test_small_consistent_result_retains_complete_source_without_advancing_date(self):
        from unittest.mock import patch
        from refresh import collect
        source = dict(SOURCE, minimum_records=3, endpoint='https://example.org/search', licence_url='https://example.org/terms')
        config = {'sources': [source]}
        stamp = '2026-12-03T00:00:00+00:00'
        prior = {'sources': [dict(source, record_count=3, checked_at=stamp, check_status='verified')],
                 'facilities': [public_record(facility(str(i)), source) for i in range(10,13)]}
        calls = []
        def retrieve(s):
            def fetch(n):
                calls.append(n)
                return page(n, [facility(str(n))])
            return collect_pages(s, fetch)
        with patch('refresh.collect_one', side_effect=retrieve), patch('refresh.print'):
            data = collect(config, prior)
            self.assertEqual(calls,[1,2,1])
            self.assertEqual(data['checked_at'],stamp)
            self.assertEqual(data['facilities'],prior['facilities'])
            self.assertEqual(data['retained_sources'], ['mb'])
            detail=data['sources'][0]
            self.assertEqual(detail['check_failed_at'],'short_inventory')
            self.assertEqual(detail['checked_at'],stamp)
            self.assertIn('2 records',detail['check_error'])
            self.assertEqual(detail['finder_comparison'], {'reported': 2, 'open': 2, 'matched': 0})
            for bad in (None, dict(prior,facilities=prior['facilities'][:2]),
                        dict(prior,sources=[dict(prior['sources'][0],endpoint='changed')]),
                        dict(prior,sources=[dict(prior['sources'][0],record_count=5)])):
                with self.assertRaises(ValueError):
                    collect(config, bad)

    def test_short_search_matches_operating_facility_numbers_only_and_expires_on_failure(self):
        import json
        import tempfile
        from unittest.mock import patch
        from refresh import collect, write_capture
        source = dict(SOURCE, minimum_records=4)
        config = {'sources': [source]}
        stamp = '2026-12-03T00:00:00+00:00'
        prior = {'sources': [dict(source, record_count=4, checked_at=stamp, check_status='verified')],
                 'facilities': [public_record(facility(str(i)), source) for i in range(10,14)]}
        # Same name and address for all. One matched ID, one new ID and one closed ID.
        rows = [facility('12'), facility('999'), dict(facility('11'), isOpen=False)]
        def retrieve(s):
            return collect_pages(s, lambda n: dict(page(1, rows), pageCount=1, recordCount=3, pageLength=3))
        with patch('refresh.collect_one', side_effect=retrieve), patch('refresh.print'):
            data = collect(config, prior)
        expected = {'reported': 3, 'open': 2, 'matched': 1}
        self.assertEqual(data['sources'][0]['finder_comparison'], expected)
        self.assertEqual(data['facilities'], prior['facilities'])
        self.assertNotIn('mb-999', json.dumps(data))
        with tempfile.TemporaryDirectory() as folder, patch('refresh.ROOT', Path(folder)):
            (Path(folder) / 'web').mkdir()
            write_capture(data)
            status = json.loads((Path(folder) / 'web/data/status.json').read_text())
            self.assertEqual(status['sources'][0]['finder_comparison'], expected)
        with patch('refresh.collect_one', side_effect=TimeoutError('timeout')), patch('refresh.print'):
            again = collect(config, data)
            self.assertNotIn('finder_comparison', again['sources'][0])
            self.assertEqual(again['sources'][0]['checked_at'], stamp)

    def test_small_malformed_finder_does_not_qualify_for_retention(self):
        from manitoba import ShortInventory
        for invalid in (dict(pageCount=7),dict(currentPage=True),dict(recordCount=0),
                        dict(childCareFacilities=[]),dict(childCareFacilities=[dict(facility(),hideLocation=None)])):
            with self.assertRaises(ValueError) as raised:
                collect_pages(dict(SOURCE,minimum_records=3), lambda n: dict(page(n,[facility(str(n))]),**invalid))
            self.assertNotIsInstance(raised.exception,ShortInventory)

    def test_partial_recovery_cannot_use_new_ids_to_hide_missing_providers(self):
        from unittest.mock import patch
        from refresh import collect
        source = dict(SOURCE, minimum_records=7)
        stamp = '2026-12-03T00:00:00+00:00'
        prior = {'sources': [dict(source, record_count=10, checked_at=stamp, check_status='verified')],
                 'facilities': [public_record(facility(str(i)), source) for i in range(10, 20)]}

        def refresh(ids, previous):
            rows = [facility(str(i)) for i in ids]
            def retrieve(s):
                return collect_pages(s, lambda n: dict(page(1, rows), pageCount=1, recordCount=len(rows),
                                                       pageLength=len(rows)))
            with patch('refresh.collect_one', side_effect=retrieve), patch('refresh.print'):
                return collect({'sources': [source]}, previous)

        # At the threshold, with and without replacements, keep the prior capture intact.
        for ids in (range(10, 18), range(12, 22)):
            result = refresh(ids, prior)
            self.assertEqual(result['facilities'], prior['facilities'])
            self.assertEqual(result['checked_at'], stamp)
            self.assertEqual(result['retained_sources'], ['mb'])
            self.assertEqual(result['sources'][0]['finder_comparison'],
                             {'reported': len(ids), 'open': len(ids), 'matched': 8})
            self.assertIn('8 of 10', result['sources'][0]['check_error'])
        # One changed ID is ordinary turnover. Reordered results are harmless.
        recovered = refresh(reversed(range(11, 21)), result)
        self.assertEqual(recovered['retained_sources'], [])
        self.assertNotIn('finder_comparison', recovered['sources'][0])
        self.assertEqual([r['id'] for r in recovered['facilities']], [f'mb-{i}' for i in range(11, 21)])
