"""Public centre contacts; private home-provider records are never persisted."""
from datetime import date
import hashlib
import re

from directory_html import document
from territories import download
from west_central import record

CATEGORIES = {'Centre', 'Home', 'Group family child care home', 'Teen parent infant centre',
              'Francophone', 'Extended hours', '24 hours', 'Accepts infants 6 weeks - 18 months',
              'Accepts infants 6 weeks - Kindergarten', 'Accepts 18 months to Kindergarten',
              'Accepts infants 6 weeks to 30 months'}
HOME_TYPES = {'Home', 'Group family child care home'}
CENTRE_TYPES = {'Centre', 'Teen parent infant centre'}


def key(value):
    return re.sub(r'\s+', ' ', value).strip().casefold()


class RegistryShell(ValueError):
    """The reviewed dynamic child-care registry no longer embeds its inventory."""


def directory(html, source):
    root = document(html)
    totals = list(root.walk(cls='nb-results'))
    containers = list(root.walk(cls='map-result'))
    # The replacement Saskatchewan finder supplies an empty client-rendered
    # registry. Never infer that it means zero centres or import unclassified rows.
    mounts = list(root.walk('div', cls='section-service-registry'))
    if (not totals and not containers and len(mounts) == 1 and not mounts[0].children
            and html.strip().lower().endswith('</html>')
            and 'Regulated Child Care Facilities in Your Community' in root.text()
            and 'window.kbServiceRegistry = {' in html
            and "registryID: '{1BAD8D1A-0A1F-46B1-B8D8-C58AA81DCA8E}'" in html
            and any(node.attrs.get('src', '').split('?')[0] == '/assets/GoS/js/service-registry.min.js'
                    for node in root.walk('script'))):
        raise RegistryShell('Saskatchewan replaced its directory with an interactive registry')
    if len(totals) != 1 or len(containers) != 1 or '</html>' not in html.lower():
        raise ValueError('Saskatchewan directory layout changed or truncated')
    total = re.search(r'([\d,]+) results\b', totals[0].text())
    items = list(containers[0].walk('li'))
    if not total or int(total[1].replace(',', '')) != len(items):
        raise ValueError('Incomplete Saskatchewan provider inventory')
    rows = {}
    stats = {'source_rows': len(items), 'home_records_excluded': 0,
             'unclassified_records_excluded': 0, 'duplicate_source_rows': 0}
    for li in items:
        text = [re.sub(r'\s+', ' ', c).strip() for c in li.children if isinstance(c, str)]
        if not text: raise ValueError('Saskatchewan category field missing')
        categories = set(filter(None, text[0].split(', ')))
        if categories - CATEGORIES: raise ValueError('Review new Saskatchewan categories')
        # Exclude before reading names, residential addresses or telephone numbers.
        if categories & HOME_TYPES:
            if categories & CENTRE_TYPES: raise ValueError('Conflicting Saskatchewan provider type')
            stats['home_records_excluded'] += 1
            continue
        if not categories & CENTRE_TYPES:
            stats['unclassified_records_excluded'] += 1
            continue
        names = list(li.walk('strong'))
        if len(names) != 1 or len(text) != 5 or text[1] or text[-1] or not text[3].endswith('|'):
            raise ValueError('Saskatchewan centre fields changed')
        name, address, phone = names[0].text(), text[2], text[3].rstrip('|').strip()
        if not name or not address: raise ValueError('Saskatchewan centre missing required facts')
        base = re.sub(r'\([^)]*\)', '', address).strip()
        location = re.search(r',\s*([^,]+),\s*SK\b', base) or re.search(r'\)\s+([^,]+),\s*SK\b', address)
        city = re.sub(r'\s+', ' ', location[1]).strip() if location else ''
        postal = re.search(r'\bS\d[A-Z]\s?\d[A-Z]\d\b', base)
        # Keep malformed source postal codes in the displayed address; never repair by guessing.
        identity = key(name) + '\0' + key(base)
        identifier = hashlib.sha256(identity.encode()).hexdigest()[:20]
        row = record('sk', identifier, name, 'Child-care centre', '', city, 'SK', postal[0] if postal else '')
        row.update(address=address, phone=phone, official_url=source['url'])
        ages = sorted(c for c in categories if c.startswith('Accepts '))
        row['age_range'] = '; '.join(c.removeprefix('Accepts ') for c in ages)
        if ages: row['ages']['under36'] = True
        if any(c.startswith('Accepts infants 6 weeks') for c in ages): row['ages']['infant'] = True
        if 'Francophone' in categories: row['languages'] = 'French'
        if 'Teen parent infant centre' in categories: row['type'] = 'Child-care centre (teen parents)'
        row['hours'] = '; '.join(sorted(categories & {'24 hours', 'Extended hours'})) or 'Not supplied'
        if '24 hours' in categories: row['operating']['overnight'] = True
        if re.match(r'(?:p\.?o\.?\s*)?box\b', address, re.I): row['address_kind'] = 'Mailing address'
        if identity in rows:
            previous = rows[identity]
            # Reviewed same-name/same-land-description pair; phone numbers differ.
            if (name != 'H.O.P. Early Learning Center' or base != 'Blk C NW 07-49-26-W2'
                    or previous['ages'] != row['ages'] or stats['duplicate_source_rows']):
                raise ValueError('Review duplicate Saskatchewan centre')
            previous['phone'] = ' / '.join(sorted({previous['phone'], phone}))
            previous['contact_note'] = 'Two source entries share this name and land address but list different phone numbers. Confirm the care location.'
            stats['duplicate_source_rows'] += 1
        else:
            rows[identity] = row
    if len(rows) < source['minimum_records']: raise ValueError('Incomplete Saskatchewan centre directory')
    return list(rows.values()), stats


def collect_source(source):
    terms = document(download(source['licence_url']).decode()).text()
    required = ('materials may be reproduced for non-commercial purposes',
                "identifiable information about private citizens may only be used with the individual's permission")
    if any(phrase not in terms for phrase in required):
        raise ValueError('Saskatchewan reuse terms require review')
    rows, stats = directory(download(source['endpoint']).decode(), source)
    return rows, {**source, **stats, 'record_count': len(rows), 'coverage_date': None,
                  'source_updated': None, 'attribution': f'© {date.today().year}, Government of Saskatchewan. Independent, non-commercial centre index; not an official version.'}
