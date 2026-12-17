"""Public centre contacts; private home-provider records are never persisted."""
from datetime import date
import hashlib
import json
from urllib.request import Request, urlopen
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


def centre_record(name, address, source):
    """Both publications use the original shortlist identity, never a result position."""
    base = re.sub(r'\([^)]*\)', '', address).strip()
    location = re.search(r',\s*([^,]+),\s*SK\b', base) or re.search(r'\)\s+([^,]+),\s*SK\b', address)
    city = re.sub(r'\s+', ' ', location[1]).strip() if location else ''
    postal = re.search(r'\bS\d[A-Z]\s?\d[A-Z]\d\b', base)
    # Keep malformed source postal codes in the displayed address; never repair by guessing.
    identity = key(name) + '\0' + key(base)
    identifier = hashlib.sha256(identity.encode()).hexdigest()[:20]
    row = record('sk', identifier, name, 'Child-care centre', '', city, 'SK', postal[0] if postal else '')
    row.update(address=address, official_url=source['url'])
    return row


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
        row = centre_record(name, address, source)
        row['phone'] = phone
        identity = row['id']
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
            if (name != 'H.O.P. Early Learning Center' or re.sub(r'\([^)]*\)', '', address).strip() != 'Blk C NW 07-49-26-W2'
                    or previous['ages'] != row['ages'] or stats['duplicate_source_rows']):
                raise ValueError('Review duplicate Saskatchewan centre')
            previous['phone'] = ' / '.join(sorted({previous['phone'], phone}))
            previous['contact_note'] = 'Two source entries share this name and land address but list different phone numbers. Confirm the care location.'
            stats['duplicate_source_rows'] += 1
        else:
            rows[identity] = row
    if len(rows) < source['minimum_records']: raise ValueError('Incomplete Saskatchewan centre directory')
    return list(rows.values()), stats


# Use the province's anonymous search semantics. The unfiltered query requests
# totals and facets only. No home-provider details are needed, even transiently.
REGISTRY_URL = 'https://www.saskatchewan.ca/sitecore/api/graph/items/web'
ROOT_ID = '{DD5D2883-6533-4158-AE02-19F832E40744}'
PAGE_SIZE = 20
AGE_LABELS = {
    '6-weeks-to-17-months-infant': ('infant', '6 weeks to 17 months'),
    '18-months-to-29-months-toddler': ('toddler', '18 to 29 months'),
    '30-months-to-kindergarten-preschool': ('preschool', '30 months to kindergarten'),
    'school-aged-spaces': ('school', 'School age'),
}
SERVICES = {'francophone', '24-hours', 'extended-hours', 'teen-parent-infant-centre'}

_SEARCH_FIELDS = '''
  query RegistrySearch($index: String, $root: String, $facets: [String!], $cursor: String, $fieldsContains: [ItemSearchFieldValuesQuery], $fieldsEquals: [ItemSearchFieldValuesQuery], $keyword: String, $sortBy: [String!], $sortDesc: Boolean, $count: Int) {
    searchExtended(index: $index, rootItem: $root, after: $cursor, facetOn: $facets,
      fieldsContains: $fieldsContains, fieldsEqual: $fieldsEquals, keyword: $keyword,
      sortBy: $sortBy, sortDesc: $sortDesc, first: $count) {
      results {
        totalCount
        pageInfo { startCursor endCursor hasNextPage hasPreviousPage }
        PROVIDER_FIELDS
      }
      facets { name values { item { id name } value count } }
    }
  }'''
_PROVIDER_FIELDS = '''items {
  item { id(format:"B") fields(excludeStandardFields:true) {
    name value ... on MultilistField { targetItems { name } }
  } }
}'''


def registry_search(public_token, root, centre, start):
    variables = {
        'index': 'service_registry_web_index', 'root': root,
        'facets': ['communities_served', 'provider_type', 'additional_criteria', 'service_offering'],
        'cursor': str(start), 'fieldsContains': [],
        'fieldsEquals': [{'name': 'provider_type', 'values': [centre]}] if centre else [],
        'sortBy': ['Title'], 'sortDesc': False, 'keyword': '', 'count': PAGE_SIZE,
    }
    query = _SEARCH_FIELDS.replace('PROVIDER_FIELDS', _PROVIDER_FIELDS if centre else '')
    request = Request(REGISTRY_URL,
                      data=json.dumps({'query': query, 'variables': variables}).encode(),
                      headers={'User-Agent': 'CoolCode CareCompass/1.0 (+https://coolcode.ca/carecompass/)',
                               'Content-Type': 'application/json'})
    request.add_unredirected_header('sc_apikey', public_token)
    with urlopen(request, timeout=60) as response:
        raw = response.read(5_000_001)
    if len(raw) > 5_000_000:
        raise ValueError('Saskatchewan search response too large')
    result = json.loads(raw)
    if result.get('errors') or not (result.get('data') or {}).get('searchExtended'):
        raise ValueError('Saskatchewan search failed or returned partial results')
    return result['data']['searchExtended']


def type_counts(page):
    facets = [f['values'] for f in page['facets'] if f['name'] == 'provider_type']
    if len(facets) != 1 or len(facets[0]) != 2:
        raise ValueError('Saskatchewan provider types changed')
    groups = {}
    for value in facets[0]:
        item, count, code = value['item'], value['count'], value['value']
        if (item['name'] not in ('centre', 'home') or item['name'] in groups
                or type(count) is not int or count < 1 or not re.fullmatch('[0-9a-f]{32}', code)
                or code != item['id'].lower()):
            raise ValueError('Invalid Saskatchewan type counts')
        groups[item['name']] = (count, code)
    if groups['centre'][1] == groups['home'][1]:
        raise ValueError('Conflicting Saskatchewan provider type IDs')
    return groups


def registry_centre(entry, source):
    fields = {f['name']: f for f in entry['fields']}
    if len(fields) != len(entry['fields']):
        raise ValueError('Repeated Saskatchewan centre field')

    def categories(name):
        return {item['name'] for item in fields[name]['targetItems']}

    if categories('Provider Type') != {'centre'}:
        raise ValueError('Saskatchewan provider is not exclusively a centre')
    services = categories('Service Offering')
    ages = categories('Additional Criteria')
    if services - SERVICES or ages - AGE_LABELS.keys():
        raise ValueError('Review new Saskatchewan registry category')
    name, address = (fields[k]['value'].strip() for k in ('Title', 'Address'))
    if not name or not address:
        raise ValueError('Saskatchewan centre missing name or address')
    row = centre_record(name, address, source)
    row['age_range'] = '; '.join(label for k, (age, label) in AGE_LABELS.items() if k in ages)
    row['ages'] = {AGE_LABELS[k][0]: True for k in AGE_LABELS if k in ages}
    if 'infant' in row['ages'] or 'toddler' in row['ages']:
        row['ages']['under36'] = True
    if 'francophone' in services:
        row['languages'] = 'French'
    if 'teen-parent-infant-centre' in services:
        row['type'] = 'Child-care centre (teen parents)'
    if '24-hours' in services:
        row['operating']['overnight'] = True
    row['hours'] = '; '.join(label for tag, label in [('24-hours','24 hours'),('extended-hours','Extended hours')]
                             if tag in services) or 'Not supplied'
    if re.match(r'(?:p\.?o\.?\s*)?box\b', address, re.I):
        row['address_kind'] = 'Mailing address'
    # The new UI does not display telephone links. Do not take contact details
    # or map coordinates from any unrendered search fields.
    row['contact_note'] = 'The current Saskatchewan finder does not display a phone number.'
    return row


def registry_pages(source, fetch):
    summary = fetch(None, 0)
    groups = type_counts(summary)
    count, centre = groups['centre']
    homes = groups['home'][0]
    total = summary['results']['totalCount']
    if type(total) is not int or total != count + homes:
        raise ValueError('Incomplete Saskatchewan provider type inventory')
    if count < source['minimum_records']:
        raise RegistryShell('Saskatchewan finder reports too few centres')
    seen, rows = set(), {}

    def page_items(start):
        page = fetch(centre, start)
        result = page['results']
        end = min(start + PAGE_SIZE, count)
        expected = {'startCursor': str(start + 1), 'endCursor': str(end),
                    'hasNextPage': end < count, 'hasPreviousPage': start > 0}
        if (type_counts(page) != groups or type(result['totalCount']) is not int or result['totalCount'] != count
                or result['pageInfo'] != expected or len(result['items']) != end - start):
            raise ValueError('Saskatchewan inventory changed or truncated')
        return [record['item'] for record in result['items']]

    for start in range(0, count, PAGE_SIZE):
        items = page_items(start)
        if not start:
            first = [item['id'] for item in items]
        for item in items:
            uid = item['id'].lower()
            if not re.fullmatch(r'\{[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\}', uid) or uid in seen:
                raise ValueError('Duplicate or invalid Saskatchewan registry ID')
            seen.add(uid)
            row = registry_centre(item, source)
            if row['id'] in rows:
                raise ValueError('Review duplicate Saskatchewan centre')
            rows[row['id']] = row
    if len(rows) != count or [item['id'] for item in page_items(0)] != first:
        raise ValueError('Saskatchewan inventory changed during collection')
    return list(rows.values()), {'source_rows': total, 'home_records_excluded': homes,
                                 'unclassified_records_excluded': 0, 'duplicate_source_rows': 0,
                                 'collection_method': 'service_registry'}


def registry_directory(html, source):
    # Read only the settings of the same reviewed registry that directory()
    # recognized. Keep the transient public search header out of data and logs.
    context = html.split('window.kbServiceRegistry = {', 1)[1].split('strings:', 1)[0]
    token = re.findall(r"apiKey: '(\{[A-Fa-f0-9-]{36}\})'", context)
    if len(token) != 1:
        raise RegistryShell('Saskatchewan public search configuration unavailable')
    if not all(s in context for s in ("providersID: '"+ROOT_ID+"'", "endpoint: '/sitecore/api/graph/items/web'",
                                      "solrIndex: 'service_registry_web_index'", 'count: 20,')):
        raise ValueError('Review new Saskatchewan registry settings')
    return registry_pages(source, lambda centre, start: registry_search(token[0], ROOT_ID, centre, start))


def earlier_contacts(rows, detail, previous):
    """Only carry earlier *published* numbers. Keep their original date on every refresh."""
    from refresh import checked_time
    detail.update(earlier_phone_count=0, earlier_phone_checked_at=None)
    old = next((s for s in (previous or {}).get('sources', []) if s['id'] == 'sk'), None)
    if not old or any(old.get(k) != detail.get(k) for k in ('endpoint', 'licence_url')):
        return
    was_interactive = old.get('collection_method') == 'service_registry'
    stamp = old.get('earlier_phone_checked_at') if was_interactive else old.get('checked_at')
    if not stamp:
        return
    if checked_time(stamp) > checked_time(old['checked_at']):
        raise ValueError('Saskatchewan earlier contact date exceeds prior source check')
    prior = {r['id']: r for r in previous['facilities'] if r['source'] == 'sk'}
    # Both editions disallow duplicate IDs. IDs alone omit parenthetical
    # addresses, so also require exact full text and a numbered street.
    for row in rows:
        before = prior.get(row['id'])
        if (not before or any(row.get(k) != before.get(k) for k in ('name', 'address', 'city'))
                or (was_interactive and before.get('phone_checked_at') != stamp)
                or not row['city'] or not re.match(r'^\d[\w-]*\s+[^,]+,', row['address'])):
            continue
        phone = before.get('phone') or ''
        if not re.fullmatch(r'[2-9]\d{2}[2-9]\d{6}', re.sub(r'\D', '', phone)):
            continue
        row.update(phone=phone, phone_checked_at=stamp,
                   contact_note=f'Earlier directory phone, checked {stamp[:10]}. Confirm the number before relying on it.')
        detail['earlier_phone_count'] += 1
        detail['earlier_phone_checked_at'] = stamp


def collect_source(source):
    terms = document(download(source['licence_url']).decode()).text()
    required = ('materials may be reproduced for non-commercial purposes',
                "identifiable information about private citizens may only be used with the individual's permission")
    if any(phrase not in terms for phrase in required):
        raise ValueError('Saskatchewan reuse terms require review')
    html = download(source['endpoint']).decode()
    try:
        rows, stats = directory(html, source)
    except RegistryShell:
        rows, stats = registry_directory(html, source)
    return rows, {**source, **stats, 'record_count': len(rows), 'coverage_date': None,
                  'source_updated': None, 'attribution': f'© {date.today().year}, Government of Saskatchewan. Independent, non-commercial centre index; not an official version.'}
