import csv
import io
from hashlib import md5
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from quebec import MINISTRY_ID, PACKAGE_ID, collect_source, parse_directory


def facility(**fields):
    return dict({
        'PROVINCE': 'QC', 'TYPE': 'CPE', 'NOM': 'CPE La Rivière', 'NOM_MUN_COMPO': 'Montréal',
        'CODE_POSTAL_COMPO': 'H1A 1A1', 'ADRESSE': '80, rue du Parc, local 1',
        'PLACE_TOTAL_POUPON': '5', 'PLACE_TOTAL': '40', 'INTERNET': 'contact@example.org',
        'telephone1': '(514) 555-0000',
    }, **fields)


def csv_data(*rows):
    stream = io.StringIO(newline='')
    writer = csv.DictWriter(stream, fieldnames=facility())
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode('utf-8-sig')


class QuebecTests(unittest.TestCase):
    def test_french_labels_contacts_and_unknowns(self):
        row, = parse_directory(csv_data(facility()))
        self.assertEqual(row['city'], 'Montréal')
        self.assertEqual(row['capacity'], 40)
        self.assertEqual(row['capacity_by_age'], {'infant': 5})
        self.assertTrue(row['ages']['infant'])
        self.assertTrue(row['ages']['under36'])
        self.assertIsNone(row['ages']['toddler'])
        self.assertIsNone(row['vacancy'])
        self.assertIsNone(row['coordinates'])

    def test_zero_and_missing_infant_capacity(self):
        for raw, expected in [('0', False), ('', None)]:
            with self.subTest(raw=raw):
                row, = parse_directory(csv_data(facility(PLACE_TOTAL_POUPON=raw)))
                self.assertIs(row['ages']['infant'], expected)
                self.assertIsNone(row['ages']['under36'])

    def test_shared_contacts_keep_single_identity_without_summing_capacity(self):
        one = facility(PLACE_TOTAL_POUPON='0')
        another = facility(PLACE_TOTAL='80', telephone1='(514) 555-0001')
        row, = parse_directory(csv_data(one, another))
        self.assertEqual(parse_directory(csv_data(another, one))[0]['id'], row['id'])
        self.assertEqual(parse_directory(csv_data(one))[0]['id'], row['id'])
        self.assertEqual(row['source_rows'], 2)
        self.assertIsNone(row['capacity'])
        self.assertIsNone(row['capacity_by_age']['infant'])
        self.assertTrue(row['ages']['infant'])
        self.assertEqual(row['phone'], '')
        rows = parse_directory(csv_data(one, facility(NOM_MUN_COMPO='Québec'),
                                        facility(ADRESSE='80, rue du Parc, local 2')))
        self.assertEqual(len({r['id'] for r in rows}), 3)

    def test_resource_validation(self):
        source = {'metadata': 'metadata', 'endpoint': 'csv', 'minimum_records': 1}
        data = csv_data(facility(), facility())
        package = {'id': PACKAGE_ID, 'owner_org': MINISTRY_ID, 'license_id': 'cc-by',
                   'license_title': 'Attribution (CC-BY 4.0)'}
        result = {'url': 'csv', 'package_id': PACKAGE_ID, 'format': 'CSV', 'last_modified': '2026-11-03T13:46:16.617830',
                  'size': len(data), 'hash': md5(data, usedforsecurity=False).hexdigest()}
        responses = [{'success': True, 'result': result}, {'success': True, 'result': package}]
        with patch('quebec.get', side_effect=responses), patch('quebec.csv_bytes', return_value=data):
            rows, meta = collect_source(source)
            self.assertEqual(meta['source_updated'], '2026-11-03')
            self.assertEqual(meta['record_count'], 1)
            self.assertEqual(meta['source_row_count'], 2)
        with patch('quebec.get', side_effect=responses), patch('quebec.csv_bytes', return_value=data[:-4]):
            with self.assertRaisesRegex(ValueError, 'incomplete'):
                collect_source(source)

    def test_licence_or_publisher_change_stops_before_download(self):
        source = {'metadata': 'metadata', 'endpoint': 'csv'}
        resource = {'format': 'CSV', 'url': 'csv', 'package_id': PACKAGE_ID}
        package = {'id': PACKAGE_ID, 'owner_org': MINISTRY_ID, 'license_id': 'cc-by',
                   'license_title': 'Attribution (CC-BY 4.0)'}
        for change in ({'license_id': 'other'}, {'license_title': 'Attribution (CC-BY 3.0)'}, {'owner_org': 'other'}):
            with self.subTest(change=change):
                responses = [{'success': True, 'result': resource},
                             {'success': True, 'result': {**package, **change}}]
                with patch('quebec.get', side_effect=responses), patch('quebec.csv_bytes') as download:
                    with self.assertRaisesRegex(ValueError, 'reuse licence'):
                        collect_source(source)
                    download.assert_not_called()

    def test_unexpected_schema_type_or_capacity_fails(self):
        for data in (b'name\nExample\n', csv_data(facility(TYPE='BC')),
                     csv_data(facility(PLACE_TOTAL='4')), csv_data(facility(PLACE_TOTAL='bad'))):
            with self.assertRaises(ValueError):
                parse_directory(data)
