"""Normalize Québec's operating CPE and garderie CSV into named contact locations."""
from collections import defaultdict
import csv
from datetime import datetime
from hashlib import md5, sha256
import io
from unicodedata import normalize
from urllib.request import Request, urlopen

from refresh import clean, get


PACKAGE_ID = 'be36f85e-e419-4978-9c34-cb5795622595'
MINISTRY_ID = '181a210b-d36a-4e63-95c2-dd8685d7cd32'
PACKAGE_API = 'https://www.donneesquebec.ca/recherche/api/3/action/package_show?id=' + PACKAGE_ID

REQUIRED = {
    'PROVINCE', 'TYPE', 'NOM', 'ADRESSE', 'NOM_MUN_COMPO', 'CODE_POSTAL_COMPO',
    'PLACE_TOTAL', 'PLACE_TOTAL_POUPON', 'telephone1', 'INTERNET'
}
FACILITY_TYPES = {'CPE': 'Centre de la petite enfance (CPE)', 'GARD': 'Garderie'}


def csv_bytes(endpoint):
    request = Request(endpoint, headers={'User-Agent': 'CoolCode Care Compass (+https://coolcode.ca/carecompass/)'})
    with urlopen(request, timeout=60) as response:
        contents = response.read(10_000_001)
    if len(contents) > 10_000_000:
        raise ValueError('Québec directory exceeds download limit')
    return contents


def capacity(text):
    if not text:
        return None
    if not text.isascii() or not text.isdecimal():
        raise ValueError('Invalid Québec capacity')
    return int(text)


def contact_record(key, group):
    # No persistent facility number is published. Full street (including unit),
    # city and provider remain stable across reordering, changes to capacities or contact details.
    identifier = 'qc-' + sha256('\x1f'.join(key).encode('utf-8')).hexdigest()[:24]
    row = group[0]
    types = {r['TYPE'] for r in group}
    if len(types) != 1:
        raise ValueError('Conflicting Québec provider types at a single contact')
    totals = [capacity(r['PLACE_TOTAL']) for r in group]
    infants = [capacity(r['PLACE_TOTAL_POUPON']) for r in group]
    for total, infant in zip(totals, infants):
        if total is not None and infant is not None and infant > total:
            raise ValueError('Québec infant capacity exceeds total')
    has_infants = True if any(n is not None and n > 0 for n in infants) else (
        False if all(n == 0 for n in infants) else None
    )
    def contact_value(field):
        values = {r[field] for r in group if r[field]}
        return values.pop() if len(values) == 1 else ''

    postal = contact_value('CODE_POSTAL_COMPO')
    return {
        'id': identifier, 'province': 'QC', 'source': 'qc', 'source_rows': len(group),
        'name': row['NOM'], 'type': FACILITY_TYPES[row['TYPE']],
        'city': row['NOM_MUN_COMPO'], 'postal': postal,
        'address': ', '.join(v for v in (row['ADRESSE'], row['NOM_MUN_COMPO'], postal) if v),
        'phone': contact_value('telephone1'), 'email': contact_value('INTERNET'),
        'website': '', 'inspection_url': '', 'inspection_dates': [], 'coordinates': None,
        'capacity': totals[0] if len(group) == 1 else None,
        'capacity_by_age': {'infant': infants[0] if len(group) == 1 else None},
        'ages': {'infant': has_infants, 'under36': True if has_infants else None,
                 'toddler': None, 'preschool': None, 'school': None},
        'age_range': '', 'programs': {}, 'operating': {}, 'hours': 'Not supplied',
        'languages': '', 'vacancy': None, 'vacancy_updated': None, 'vacancy_by_age': {},
    }


def parse_directory(data):
    reader = csv.DictReader(io.StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
    if not REQUIRED.issubset(reader.fieldnames or []):
        raise ValueError('Québec directory is missing required columns')
    groups = defaultdict(list)
    for item in reader:
        if None in item or any(item[field] is None for field in REQUIRED):
            raise ValueError('Incomplete Québec CSV row')
        row = {field: clean(item[field]) for field in REQUIRED}
        if row['PROVINCE'] != 'QC' or row['TYPE'] not in FACILITY_TYPES:
            raise ValueError('Unexpected Québec region or facility type')
        key = tuple(normalize('NFC', row[field].casefold()) for field in ('NOM_MUN_COMPO', 'ADRESSE', 'NOM'))
        if not all(key):
            raise ValueError('Missing Québec contact identity')
        groups[key].append(row)
    return [contact_record(key, group) for key, group in sorted(groups.items())]


def collect_source(source):
    response = get(source['metadata'])
    if response.get('success') is not True:
        raise ValueError('Québec resource metadata unavailable')
    metadata = response['result']
    if metadata['format'].upper() != 'CSV' or metadata['url'] != source['endpoint']:
        raise ValueError('Unexpected Québec directory resource')
    package_response = get(PACKAGE_API)
    package = package_response['result']
    if (package_response.get('success') is not True or package.get('id') != PACKAGE_ID
            or metadata.get('package_id') != PACKAGE_ID or package.get('owner_org') != MINISTRY_ID
            or package.get('license_id') != 'cc-by'
            or '(cc-by 4.0)' not in package.get('license_title', '').casefold()):
        raise ValueError('Review the Québec dataset publisher and reuse licence before collecting')
    content = csv_bytes(source['endpoint'])
    # CKAN publishes the byte length and MD5 checksum for this uploaded file.
    if len(content) != metadata['size'] or md5(content, usedforsecurity=False).hexdigest() != metadata['hash']:
        raise ValueError('Québec directory is incomplete or changed since metadata retrieval')
    records = parse_directory(content)
    if len(records) < source['minimum_records']:
        raise ValueError('Incomplete Québec directory')
    modified = datetime.fromisoformat(metadata['last_modified']).date().isoformat()
    return records, {
        **source, 'record_count': len(records), 'source_updated': modified, 'coverage_date': None,
        'source_row_count': sum(row['source_rows'] for row in records),
    }
