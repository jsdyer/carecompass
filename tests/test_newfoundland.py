import json
import sys
import unittest
from html import escape
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from newfoundland import HEADERS, PERMISSION, centre, collect_source, directory_page, full_directory, map_centres, months

SOURCE = {'id': 'nl', 'minimum_records': 1,
          'endpoint': 'https://childcare.gov.nl.ca/public/ccr/search',
          'listing_url': 'https://childcare.gov.nl.ca/public/ccr/childcare?apply_table_filters=1&keyword=',
          'licence_metadata': 'https://www.gov.nl.ca/disclaimer/'}


def listing(identifier='10'):
    return {'id': identifier, 'name': 'Example & Friends', 'city': "St. John's",
            'street': '10 Example Road', 'email': 'office@example.ca', 'operating_grant': True}


def directory(rows, total=None, page_url='/public/ccr/childcare/?page-size=500'):
    heading = ''.join(f'<th>{escape(value)}</th>' for value in HEADERS)
    body = ''
    for row in rows:
        cells = [escape(row['name']), escape(row['city']), 'Private contact name',
                 f'<a href="mailto:{row["email"]}">Email</a>', escape(row['street']),
                 'Yes' if row['operating_grant'] else 'No',
                 f'<a href="/public/ccr/details?id={row["id"]}">Details</a>']
        body += '<tr>' + ''.join(f'<td>{value}</td>' for value in cells) + '</tr>'
    return (f'<table class="list"><tr>{heading}</tr>{body}</table>'
            f'<p>Records 1 - {len(rows)} of {total or len(rows)}</p>'
            f'<select><option url="{escape(page_url, quote=True)}">500</option></select>')


def mapped(row=None, ages='2 years, 6 months to 12 years, 11 months'):
    row = row or listing()
    return {'id': row['id'], 'title': row['name'], 'lat': '47.56', 'lon': '-52.71',
            'descr': f'<h3>{escape(row["name"])}</h3><p>(Ages {ages})<br/>'
                     f'Contact: Private contact name<br/>{escape(row["street"])}<br/>'
                     f'{escape(row["city"])}<br/>7095550100</p>'}


def map_page(rows):
    return ('var provider_locations = ' + json.dumps(rows) + '\n'
            'var frc_locations = [{"id":"resource-centre"}];\n'
            'var family_locations = [{"title":"Private family home aggregate"}];')


class NewfoundlandTests(unittest.TestCase):
    def test_community_only_requires_both_sources_to_omit_the_street(self):
        row = dict(listing(), street='')
        _, _, listings = directory_page(directory([row]))
        point = mapped(row)
        point['descr'] = point['descr'].replace('<br/><br/>', '<br/>')
        result = centre(point, listings[row['id']], SOURCE)
        self.assertEqual(result['address'], "St. John's, NL")
        self.assertIsNone(result['coordinates'])
        self.assertIn('Community only', result['address_kind'])
        with self.assertRaises(ValueError):
            centre(mapped(), row, SOURCE)
        with self.assertRaises(ValueError):
            centre(point, dict(row, city='Another community'), SOURCE)
        with self.assertRaises(ValueError):
            directory_page(directory([dict(row, city='')]))

    def test_complete_import_preserves_exact_ages_and_unknowns(self):
        rows = [listing(), listing('11')]
        html = directory(rows)
        with patch('newfoundland.download', side_effect=[PERMISSION, html, map_page([mapped(r) for r in rows]), html]):
            records, detail = collect_source(SOURCE)
        self.assertEqual([r['id'] for r in records], ['nl-10', 'nl-11'])
        self.assertEqual(detail['record_count'], 2)
        self.assertIsNone(detail['source_updated'])
        self.assertIsNone(detail['coverage_date'])
        row = records[0]
        self.assertEqual(row['age_months'], {'minimum': 30, 'maximum': 155})
        self.assertEqual(row['ages'], {'under36': True})
        self.assertTrue(row['operating_grant'])
        self.assertEqual(row['email'], 'office@example.ca')
        self.assertEqual(row['official_url'], 'https://childcare.gov.nl.ca/public/ccr/details?id=10')
        for key in ('capacity', 'vacancy', 'vacancy_updated'):
            self.assertIsNone(row[key])
        self.assertEqual(row['postal'], '')
        self.assertEqual(row['operating'], {})
        self.assertNotIn('Private contact name', json.dumps(records))
        self.assertNotIn('resource-centre', json.dumps(records))
        self.assertNotIn('family home aggregate', json.dumps(records))

    def test_age_threshold_is_not_a_separate_program_classification(self):
        row = centre(mapped(ages='3 years to 6 years'), listing(), SOURCE)
        self.assertEqual(row['ages'], {'under36': False})
        self.assertEqual(months('18 months'), 18)
        self.assertEqual(months('0 years, 6 months'), 6)
        for value in ('unknown', '2 years, 12 months', '19 years', '-1 years'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                months(value)
        with self.assertRaisesRegex(ValueError, 'Reversed'):
            centre(mapped(ages='6 years to 3 years'), listing(), SOURCE)

    def test_offered_complete_page_is_followed_and_verified(self):
        first, second = listing(), listing('11')
        with patch('newfoundland.download', return_value=directory([first, second])) as fetch:
            endpoint, total, rows = full_directory(directory([first], total=2), SOURCE)
        self.assertEqual(total, 2)
        self.assertEqual(set(rows), {'10', '11'})
        fetch.assert_called_once_with(endpoint)
        self.assertTrue(endpoint.startswith('https://childcare.gov.nl.ca/public/ccr/childcare/'))
        with patch('newfoundland.download') as fetch, self.assertRaisesRegex(ValueError, 'pagination link'):
            full_directory(directory([first], total=2, page_url='https://other.example/collect'), SOURCE)
        fetch.assert_not_called()
        with patch('newfoundland.download', return_value=directory([first], total=2)), self.assertRaises(ValueError):
            full_directory(directory([first], total=2), SOURCE)

    def test_truncated_duplicate_or_changed_directory_is_rejected(self):
        good = directory([listing()])
        bad_pages = [good.replace('</table>', ''), good.replace('of 1', 'of 0'),
                     good.replace('Operating Grant', 'Funding'), directory([listing(), listing()])]
        for html in bad_pages:
            with self.subTest(html=html), self.assertRaises(ValueError):
                directory_page(html)
        with self.assertRaisesRegex(ValueError, 'identities disagree'):
            centre(mapped(), {**listing(), 'street': 'Changed street'}, SOURCE)
        for rows in ([mapped(), mapped()], [{**mapped(), 'id': 'bad'}]):
            with self.assertRaises(ValueError):
                map_centres(map_page(rows))

    def test_list_map_and_final_inventory_must_agree(self):
        original = directory([listing()])
        changed = directory([{**listing(), 'name': 'Renamed centre'}])
        for mapped_rows, final, message in [([mapped(listing('11'))], original, 'differs'),
                                            ([mapped()], changed, 'changed during collection')]:
            with patch('newfoundland.download', side_effect=[PERMISSION, original, map_page(mapped_rows), final]):
                with self.assertRaisesRegex(ValueError, message):
                    collect_source(SOURCE)

    def test_missing_reuse_permission_stops_before_directory_download(self):
        with patch('newfoundland.download', return_value='Terms changed') as fetch:
            with self.assertRaisesRegex(ValueError, 'reuse permission'):
                collect_source(SOURCE)
        fetch.assert_called_once_with(SOURCE['licence_metadata'])
