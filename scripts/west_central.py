"""Read dated Ontario and Alberta child care releases from the provincial catalogues."""
import calendar
from collections import defaultdict
from datetime import date, datetime
import io
import json
import re
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import alberta_inspections
from directory_csv import directory_rows


ON_COLUMNS = {
    'Report Snapshot Date', 'Child Care Site Name', 'Licence Number', 'Licence Status',
    'Program Type Desc', 'Program Option', 'Language of Service Desc', 'Street Number',
    'Street Name', 'Street Type', 'City', 'Province', 'Postal Code',
}
AB_COLUMNS = {
    'Program_ID_hash', 'Program_Name', 'Program_Address', 'Program_City', 'Postal_Code',
    'Phone_Number', 'Type_of_Program', 'Day_Care', 'Out_of_School_Care', 'Preschool', 'Capacity',
}
SHEET_NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
MAX_FILE_BYTES = 25_000_000


def download(url):
    request = Request(url, headers={'User-Agent': 'CoolCode CareCompass/1.0 (+https://coolcode.ca/carecompass/)', 'Accept': '*/*'})
    with urlopen(request, timeout=60) as response:
        data = response.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise ValueError('Directory download exceeds response budget')
    return data


def latest_release(source, package):
    """Choose by coverage period. A re-uploaded older release may have a later edit date."""
    releases = []
    for resource in package['resources']:
        if resource.get('state') != 'active' or not resource.get('url'):
            continue
        if source == 'on':
            if (resource.get('format', '').upper() != 'XLSX' or resource.get('language') != 'english'
                    or not resource.get('data_range_end')):
                continue
            period = date.fromisoformat(resource['data_range_end'])
        else:
            if resource.get('format', '').upper() != 'CSV':
                continue
            match = re.fullmatch(r'Child Care Information\s*[-–]\s*(\w+ \d{4})', resource['name'], re.I)
            if not match:
                continue
            month = datetime.strptime(match[1], '%B %Y').date()
            period = month.replace(day=calendar.monthrange(month.year, month.month)[1])
        releases.append((period, resource))

    if not releases:
        raise ValueError('No dated child care release found for ' + source)
    period, resource = max(releases, key=lambda item: (item[0], item[1].get('last_modified') or ''))
    return period, resource


def xlsx_rows(data, required=ON_COLUMNS):
    # The reviewed workbook contains one table. Refuse unreviewed multi-sheet releases.
    with ZipFile(io.BytesIO(data)) as archive:
        sheets = [n for n in archive.namelist() if re.fullmatch(r'xl/worksheets/[^/]+\.xml', n)]
        if len(sheets) != 1 or sum(entry.file_size for entry in archive.infolist()) > 100_000_000:
            raise ValueError('Unexpected licensing workbook layout or size')
        workbook = ET.fromstring(archive.read('xl/workbook.xml'))
        properties = workbook.find(SHEET_NS + 'workbookPr')
        if properties is not None and properties.get('date1904') in ('1', 'true'):
            raise ValueError('Unexpected licensing workbook calendar')
        strings = []
        if 'xl/sharedStrings.xml' in archive.namelist():
            shared = ET.fromstring(archive.read('xl/sharedStrings.xml'))
            strings = [''.join(t.text or '' for t in entry.iter(SHEET_NS + 't')) for entry in shared]

        headers = {}
        with archive.open(sheets[0]) as sheet:
            for _, row in ET.iterparse(sheet, events=('end',)):
                if row.tag != SHEET_NS + 'row':
                    continue
                values = {}
                for cell in row.findall(SHEET_NS + 'c'):
                    column = re.fullmatch(r'([A-Z]+)\d+', cell.attrib['r'])[1]
                    value = cell.findtext(SHEET_NS + 'v', '')
                    if cell.get('t') == 's':
                        value = strings[int(value)]
                    elif cell.get('t') == 'inlineStr':
                        value = ''.join(t.text or '' for t in cell.iter(SHEET_NS + 't'))
                    values[column] = value.strip()
                row.clear()
                if not any(values.values()):
                    continue
                if not headers:
                    headers = values
                    if not required.issubset(headers.values()) or len(set(headers.values())) != len(headers):
                        raise ValueError('Licensing workbook headers changed')
                else:
                    yield {key: values.get(col, '') for col, key in headers.items()}


def record(province, identifier, name, kind, street, city, address_province, postal):
    if not identifier or not name:
        raise ValueError('Child care record missing its identifier or name')
    return {
        'id': province + '-' + identifier, 'source': province, 'province': province.upper(),
        'name': name, 'type': kind, 'city': city, 'postal': postal,
        'address': ', '.join(value for value in (street, city, address_province, postal) if value),
        'phone': '', 'email': '', 'website': '', 'inspection_url': '', 'inspection_dates': [],
        'coordinates': None, 'ages': {}, 'programs': {}, 'operating': {},
        'hours': 'Not supplied', 'languages': '', 'vacancy': None, 'vacancy_updated': None,
        'vacancy_by_age': {}, 'capacity': None,
    }


def ontario_records(rows, period):
    records = []
    ids = set()
    inactive = 0
    excel_serial = str((period - date(1899, 12, 30)).days)
    for row in rows:
        if row['Report Snapshot Date'] not in (excel_serial, period.isoformat()):
            raise ValueError('Ontario row date differs from catalogue edition')
        status = row['Licence Status'].casefold()
        if status == 'inactive':
            inactive += 1
            continue
        if status != 'active':
            raise ValueError('Unknown Ontario licence status')
        licence = row['Licence Number']
        if not re.fullmatch(r'[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*', licence) or licence in ids:
            raise ValueError('Invalid or duplicated active Ontario licence')
        ids.add(licence)
        kind = row['Program Type Desc']
        if kind == 'Home Child Care Agency':
            kind = 'Home child care agency (office)'
        street = ' '.join(v for v in (row['Street Number'], row['Street Name'], row['Street Type']) if v)
        entry = record('on', licence, row['Child Care Site Name'], kind, street,
                       row['City'], row['Province'], row['Postal Code'])
        entry['languages'] = row['Language of Service Desc']
        options = row['Program Option'].casefold()
        # Explicitly listed options describe the licence. An omitted option is unknown.
        entry['programs'] = {key: True for key, term in (
            ('full_day', 'full day'), ('part_day', 'half day'), ('school', 'before school'),
            ('school', 'after school')) if term in options}
        entry['operating'] = {key: True for key in ('weekend', 'overnight') if key in options}
        records.append(entry)
    return records, {'source_rows': len(records) + inactive, 'inactive_records_excluded': inactive}


def optional(value):
    return '' if value.casefold() in ('', 'null', 'n/a') else value


def alberta_records(data, period=None):
    required = AB_COLUMNS | set(alberta_inspections.FIELDS) if period else AB_COLUMNS
    rows = directory_rows(data, required, 'Alberta')
    grouped = defaultdict(list)
    programs = {}
    row_count = 0
    for row in rows:
        row_count += 1
        # Multiple inspection rows may refer to one program.
        fields = {key: optional(row[key].strip()) for key in AB_COLUMNS}
        identifier = fields['Program_ID_hash']
        if not re.fullmatch(r'[0-9a-f]{32}', identifier):
            raise ValueError('Invalid Alberta program identifier')
        if identifier in programs and programs[identifier] != fields:
            raise ValueError('Conflicting Alberta program details in one edition')
        programs[identifier] = fields
        if period:
            grouped[identifier].append(alberta_inspections.inspection(row))

    records = []
    for identifier, fields in programs.items():
        kind = {'Home Based': 'Home-based program', 'Facility Based': 'Facility-based program'}.get(
            fields['Type_of_Program'], fields['Type_of_Program'])
        entry = record('ab', identifier, fields['Program_Name'], kind, fields['Program_Address'],
                       fields['Program_City'], 'AB', fields['Postal_Code'])
        entry['phone'] = fields['Phone_Number']
        capacity = fields['Capacity']
        if capacity:
            if not capacity.isdigit():
                raise ValueError('Invalid Alberta licensed capacity')
            entry['capacity'] = int(capacity)
        for key, column in (('daycare', 'Day_Care'), ('school', 'Out_of_School_Care'), ('preschool', 'Preschool')):
            flag = fields[column].casefold()
            if flag not in ('true', 'false', ''):
                raise ValueError('Unknown Alberta program flag')
            entry['programs'][key] = {'true': True, 'false': False}.get(flag)
        records.append(entry)
    stats = {'source_rows': row_count}
    if period:
        stats['inspections'] = alberta_inspections.attach(records, grouped, period)
    return records, stats


def collect_source(source):
    source_id = source['id']
    if source_id not in ('on', 'ab'):
        raise ValueError('Unreviewed child care source')
    response = json.loads(download(source['endpoint']))
    if not response.get('success'):
        raise ValueError('Provincial catalogue unavailable')
    package = response['result']
    if package.get('license_id') != {'on': 'OGL-ON-1.0', 'ab': 'OGLA'}[source_id]:
        raise ValueError('Provincial dataset licence changed')
    period, resource = latest_release(source_id, package)
    location = urlsplit(resource['url'])
    hosts = {'on': ('data.ontario.ca', 'files.ontario.ca'), 'ab': ('open.alberta.ca',)}
    if location.scheme != 'https' or location.hostname not in hosts[source_id]:
        raise ValueError('Unexpected provincial download host')
    data = download(resource['url'])
    if resource.get('size') and len(data) != int(resource['size']):
        raise ValueError('Incomplete provincial directory download')
    if source_id == 'on':
        records, stats = ontario_records(xlsx_rows(data), period)
    else:
        records, stats = alberta_records(data, period)
    if len(records) < source['minimum_records']:
        raise ValueError('Incomplete provincial program inventory')
    return records, {
        **source, **stats, 'record_count': len(records), 'coverage_date': period.isoformat(),
        'source_updated': resource.get('last_modified'), 'resource_url': resource['url'],
    }
