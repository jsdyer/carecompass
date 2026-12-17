import csv
from datetime import date
import io
import json
from pathlib import Path
from string import ascii_uppercase
import sys
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from west_central import AB_COLUMNS, ON_COLUMNS, SHEET_NS, alberta_records, collect_source, latest_release, ontario_records, xlsx_rows


OCTOBER = date(2026, 10, 31)


def on_row(**fields):
    base = dict.fromkeys(ON_COLUMNS, '')
    return base | {
        'Report Snapshot Date': '46326', 'Licence Number': '00123', 'Licence Status': 'Active',
        'Child Care Site Name': 'Example agency', 'Program Type Desc': 'Home Child Care Agency',
        'Program Option': 'Full Day(6 hours or more in a day), After school, Overnight',
        'City': 'Example', 'Province': 'QC', 'Language of Service Desc': 'English, French, Other, Spanish',
    } | fields


def workbook(rows):
    headers = sorted(ON_COLUMNS)
    root = ET.Element(SHEET_NS + 'worksheet')
    sheet = ET.SubElement(root, SHEET_NS + 'sheetData')
    for number, values in enumerate([headers] + [[row[key] for key in headers] for row in rows], start=1):
        xml_row = ET.SubElement(sheet, SHEET_NS + 'row')
        for letter, value in zip(ascii_uppercase, values):
            if not value:
                continue  # Real worksheets can omit blank cells.
            cell = ET.SubElement(xml_row, SHEET_NS + 'c', {'t': 'inlineStr', 'r': letter + str(number)})
            inline = ET.SubElement(cell, SHEET_NS + 'is')
            ET.SubElement(inline, SHEET_NS + 't').text = value
    stream = io.BytesIO()
    with ZipFile(stream, 'w') as archive:
        archive.writestr('xl/workbook.xml', '<workbook/>')
        archive.writestr('xl/worksheets/sheet1.xml', ET.tostring(root))
    return stream.getvalue()


def ab_row(**fields):
    return dict.fromkeys(AB_COLUMNS, '') | {
        'Program_ID_hash': 'a' * 32, 'Program_Name': 'Example Centre', 'Type_of_Program': 'Facility Based',
        'Capacity': '30', 'Day_Care': 'TRUE', 'Preschool': 'FALSE', 'Out_of_School_Care': 'TRUE', 'Program_City': 'CALGARY',
        'Phone_Number': '4030000000', 'Inspection_Reason': 'New licence',
    } | fields


def csv_bytes(rows):
    data = io.StringIO(newline='')
    writer = csv.DictWriter(data, fieldnames=sorted(AB_COLUMNS) + ['Inspection_Date', 'Inspection_Reason', 'Non_Compliance', 'Enforcement_Action', 'Remedy_Date'])
    writer.writeheader()
    writer.writerows(rows)
    return data.getvalue().encode('utf-8-sig')


class ProvincialReleasesTests(unittest.TestCase):
    def test_ontario_cell_positions_agency_and_active_licences_only(self):
        data = workbook([on_row(), on_row(**{'Licence Number': '00821', 'Licence Status': 'Inactive'})])
        result, detail = ontario_records(xlsx_rows(data), OCTOBER)
        self.assertEqual(detail, {'source_rows': 2, 'inactive_records_excluded': 1})
        self.assertEqual(len(result), 1)
        item = result[0]
        self.assertEqual(item['id'], 'on-00123')
        self.assertEqual(item['type'], 'Home child care agency (office)')
        self.assertEqual(item['address'], 'Example, QC')
        self.assertEqual(item['languages'], 'English, French, Other, Spanish')
        self.assertEqual(item['programs'], {'full_day': True, 'school': True})
        self.assertEqual(item['operating'], {'overnight': True})
        self.assertEqual(item['ages'], {})
        self.assertIsNone(item['coordinates'])
        self.assertIsNone(item['vacancy'])

    def test_ontario_preserves_hyphenated_licences(self):
        records, _ = ontario_records([on_row(**{'Licence Number': 'P2I-69'})], OCTOBER)
        self.assertEqual(records[0]['id'], 'on-P2I-69')

    def test_ontario_duplicate_status_and_mismatched_edition_fail_closed(self):
        for rows in ([on_row(), on_row()], [on_row(**{'Licence Status': 'Unknown'})],
                     [on_row(**{'Report Snapshot Date': '46325'})]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                ontario_records(rows, OCTOBER)

    def test_alberta_aggregates_inspections_once_and_retains_unknowns(self):
        data = csv_bytes([ab_row(), ab_row(Inspection_Reason='Complaint'),
                          ab_row(Program_ID_hash='b' * 32, Capacity='null', Preschool='')])
        result, metadata = alberta_records(data)
        self.assertEqual(metadata['source_rows'], 3)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]['capacity'], 30)
        self.assertEqual(result[0]['programs'], {'daycare': True, 'school': True, 'preschool': False})
        self.assertIsNone(result[0]['vacancy'])
        self.assertIsNone(result[0]['coordinates'])
        self.assertEqual(result[0]['ages'], {})
        self.assertIsNone(result[1]['capacity'])
        self.assertIsNone(result[1]['programs']['preschool'])

    def test_alberta_conflicts_and_schema_drift_reject_publication(self):
        for rows in ([ab_row(), ab_row(Capacity='31')], [ab_row(Preschool='N')], [ab_row(Program_ID_hash='null')]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                alberta_records(csv_bytes(rows))
        with self.assertRaises(ValueError):
            alberta_records(b'Name,Address\nExample,123 Ave\n')

    def test_release_selection_uses_edition_and_ignores_other_workbooks(self):
        resource = {'state': 'active', 'format': 'XLSX', 'language': 'english',
                    'data_range_end': '2026-10-31', 'url': 'file'}
        older = resource | {'data_range_end': '2026-09-30', 'last_modified': '2026-11-25'}
        dictionary = {'state': 'active', 'format': 'XLSX', 'language': 'english', 'url': 'dictionary'}
        fr_only = resource | {'language': 'french', 'data_range_end': '2026-11-30'}
        self.assertEqual(latest_release('on', {'resources': [older, resource, fr_only, dictionary]}),
                         (OCTOBER, resource))
        september = {'state': 'active', 'format': 'CSV', 'name': 'Child Care Information - September 2026', 'url': 'file'}
        self.assertEqual(latest_release('ab', {'resources': [september, september | {'name': 'Data dictionary'}]})[0],
                         date(2026, 9, 30))

    def test_source_edition_and_modified_timestamp_are_separate(self):
        content = csv_bytes([ab_row(Inspection_Date='2026-09-05')])
        resource = {'state': 'active', 'format': 'CSV', 'name': 'Child Care Information - September 2026',
                    'url': 'https://open.alberta.ca/example.csv', 'size': len(content),
                    'last_modified': '2026-11-03T20:41:14'}
        package = json.dumps({'success': True, 'result': {'resources': [resource], 'license_id': 'OGLA'}}).encode()
        config = {'id': 'ab', 'endpoint': 'https://open.alberta.ca/example-api', 'minimum_records': 1}
        with patch('west_central.download', side_effect=[package, content]):
            _, detail = collect_source(config)
        self.assertEqual(detail['source_updated'], '2026-11-03T20:41:14')
        self.assertEqual(detail['coverage_date'], '2026-09-30')
        self.assertEqual(detail['record_count'], 1)
        with patch('west_central.download', side_effect=[package, b'short']):
            with self.assertRaisesRegex(ValueError, 'Incomplete'):
                collect_source(config)
