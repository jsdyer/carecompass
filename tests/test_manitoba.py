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
