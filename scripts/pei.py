"""Minimal public business facts reviewed through the registry's public interface.

No provider descriptions, photographs, contact-person names or home listings.
A build never advances the browser review date.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from west_central import record

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ['id', 'name', 'type', 'address', 'phone', 'ages', 'hours', 'options']
TYPES = {'Early Childhood Centres', 'Early Years Centres', 'School Aged Centres', 'Pre-school Centres'}
AGES = {'Under 2 Years', '2 Years', '3 Years', '4 Years', '5 Years', 'School Age'}
OPTIONS = {'Part Time', 'Seasonal', 'Francophone', 'Alternate Hours'}


def reviewed_records(capture, source):
    if capture.get('schema') != 1 or capture.get('fields') != FIELDS or capture.get('url') != source['endpoint']:
        raise ValueError('Unreviewed PEI capture format or source')
    stamp = datetime.fromisoformat(capture['reviewed_at'].replace('Z', '+00:00'))
    if not stamp.tzinfo or stamp > datetime.now(timezone.utc): raise ValueError('Invalid PEI review date')
    sizes = capture['page_sizes']
    if (not sizes or any(size != 10 for size in sizes[:-1]) or not 1 <= sizes[-1] <= 10
            or sum(sizes) != capture['source_rows'] or capture['home_records_excluded'] < 0
            or len(capture['centres']) + capture['home_records_excluded'] != capture['source_rows']):
        raise ValueError('Incomplete PEI browser inventory')
    rows, seen = [], set()
    for values in capture['centres']:
        if len(values) != len(FIELDS) or not all(isinstance(v, str) for v in values):
            raise ValueError('PEI field layout changed')
        identifier, name, kind, address, phone, age_text, hours, options_text = values
        if not re.fullmatch(r'[A-Za-z0-9]+', identifier) or identifier.casefold() in seen or kind not in TYPES:
            raise ValueError('Unreviewed or duplicate PEI centre')
        seen.add(identifier.casefold())
        parts = [part.strip() for part in address.split(',') if part.strip()]
        if parts and parts[-1] == 'PE': parts.pop()
        if len(parts) < 2 or not name.strip(): raise ValueError('PEI centre address or name missing')
        ages = set(age_text.split(', ')) if age_text not in ('', 'Not Specified') else set()
        options = set(options_text.split(', ')) if options_text else set()
        if ages - AGES or options - OPTIONS: raise ValueError('Review changed PEI age or option wording')
        row = record('pe', identifier, name, kind, ', '.join(parts[:-1]), parts[-1], 'PE', '')
        row.update(phone=phone, hours=hours or 'Not supplied',
                   official_url='https://peichildcareregistry.com/centredetails.php?CentreID=' + identifier,
                   age_range=age_text if ages else '')
        # The registry says under two, not the province-specific infant/toddler cutoffs.
        if ages & {'Under 2 Years', '2 Years'}: row['ages']['under36'] = True
        if ages & {'3 Years', '4 Years', '5 Years'}: row['ages']['preschool'] = True
        if 'School Age' in ages: row['ages']['school'] = True
        if kind == 'School Aged Centres': row['programs']['school'] = True
        if kind == 'Pre-school Centres': row['programs']['preschool'] = True
        # Part time does not mean part-day; alternate hours do not prove overnight care.
        if 'Francophone' in options: row['languages'] = 'French'
        if re.match(r'(?:PO BOX|RR #)', address): row['address_kind'] = 'Mailing address'
        if phone and not re.fullmatch(r'(?:1-)?\d{3}-\d{3}-\d{4}', phone):
            row['phone'] = ''
            row['contact_note'] = 'The registry phone number has an unexpected format. Open the official profile to confirm it.'
        rows.append(row)
    if len(rows) < source['minimum_records']: raise ValueError('Incomplete PEI centre capture')
    return rows, {**source, 'record_count': len(rows), 'source_rows': capture['source_rows'],
                  'home_records_excluded': capture['home_records_excluded'], 'page_count': len(sizes),
                  'checked_at': capture['reviewed_at'], 'check_status': 'reviewed',
                  'refresh_method': 'browser_review', 'coverage_date': None, 'source_updated': None}


def collect_source(source):
    return reviewed_records(json.loads((ROOT / 'data/pei-reviewed.json').read_text()), source)
