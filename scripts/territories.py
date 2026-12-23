"""Reviewed territorial directories. Unknown services and openings remain unknown."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import hashlib
from http.client import IncompleteRead
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import Request, urlopen

from directory_html import document
from directory_http import read_complete
from west_central import record

ROOT = Path(__file__).resolve().parents[1]
NT_HEADERS = ['Establishment', 'Location', 'Status', 'Enroled in CCFR Subsidy']
# The final page repeats this provider with conflicting CCFR values (reviewed 2026-11-29).
NT_REPEATED_PROFILE = 'https://www.ece.gov.nt.ca/en/content/tetlitz-zheh-aboriginal-headstart'
YT_PANES = ('nav-early-learning-and-child-care-centres', 'nav-family-day-homes', 'nav-communities')
PERMISSIONS = {
    'yt': 'may be printed, copied or reproduced for non-commercial purposes only',
    'nt': 'reproduced or redistributed for non-commercial purposes',
    'nu': 'readily available for non-commercial use by visitors',
}


class SourceUnavailable(RuntimeError):
    """A transport failure, distinct from a changed or invalid directory."""


class TransientFailure(SourceUnavailable):
    """A temporary gateway error or timeout after the normal download retries."""


class PermissionPageUnavailable(SourceUnavailable):
    """The permission page could not be retrieved to complete the full source check."""


def download(url, *, retry=True):
    delays = (2, 4, 20) if retry else ()
    for attempt in range(len(delays) + 1):
        try:
            req = Request(url, headers={
                'User-Agent': 'Mozilla/5.0 (compatible; CoolCode CareCompass/1.0; +https://coolcode.ca/carecompass/)',
                'Accept': 'text/html,application/pdf;q=0.9,*/*;q=0.8',
                'Accept-Language': 'en-CA,en;q=0.9',
            })
            with urlopen(req, timeout=60) as response:
                return read_complete(response, 5_000_000)
        except HTTPError as exc:
            # Allow a single longer recovery interval for a failing upstream gateway.
            retries = 3 if exc.code in (502, 503, 504) else 2 if exc.code in (429, 500) else 0
            if not retry or attempt >= retries:
                failure = TransientFailure if exc.code in (502, 503, 504) else SourceUnavailable
                raise failure(f'Territorial source download failed: {url} ({exc})') from exc
        # A closing gateway can surface as RemoteDisconnected (ConnectionError)
        # before headers, or as a short read. Never parse a partial response.
        except (URLError, TimeoutError, ConnectionError, IncompleteRead) as exc:
            if not retry or attempt >= 2:
                cause = getattr(exc, 'reason', exc)
                transient = isinstance(cause, (TimeoutError, ConnectionError, IncompleteRead))
                failure = TransientFailure if transient else SourceUnavailable
                raise failure(f'Territorial source download failed: {url} ({exc})') from exc
        time.sleep(delays[attempt])


def identifier(*parts):
    return hashlib.sha256('\0'.join(parts).encode()).hexdigest()[:20]


def unique(rows):
    if not rows or len({row['id'] for row in rows}) != len(rows):
        raise ValueError('Empty or duplicate territorial provider inventory')
    return rows


def yukon(html, source):
    root = document(html)
    stamps = [n.text() for n in root.walk(cls='node-date-modified')]
    if len(stamps) != 1 or not re.fullmatch(r'Last updated: \d{4}-\d{2}-\d{2}', stamps[0]):
        raise ValueError('Yukon directory update date missing')
    updated = date.fromisoformat(stamps[0].split(': ')[1]).isoformat()
    rows = []
    for pane_id in YT_PANES:
        panes = [n for n in root.walk() if n.attrs.get('id') == pane_id]
        if len(panes) != 1:
            raise ValueError('Yukon directory section missing: ' + pane_id)
        area = pending = ''
        pane_count = 0
        for node in panes[0].walk():
            if node.tag in ('h3', 'h4'):
                if pending: raise ValueError('Yukon provider has no details: ' + pending)
                # The publisher uses h4 for this one neighbourhood heading.
                if node.tag == 'h3' or node.text() == 'Whistle Bend':
                    area = node.text()
                else:
                    pending = node.text().rstrip(':').strip()
            elif node.tag == 'ul' and pending:
                fields = [n.text() for n in node.walk('li')]
                licence = [re.fullmatch(r'(?:Open )?licensed for (\d+) children[:;]\s*(.+)', f, re.I) for f in fields]
                licence = [m for m in licence if m]
                addresses = [f.split(':', 1)[1].strip() for f in fields if f.startswith(('Address:', 'Location:'))]
                phones = [f.removeprefix('Phone:').strip() for f in fields if f.startswith('Phone:')]
                if not area or len(licence) != 1 or len(addresses) != 1 or len(phones) != 1:
                    raise ValueError('Yukon provider layout changed: ' + pending)
                if any(re.search(r'\bclosed\b', f, re.I) for f in fields):
                    raise ValueError('Review newly closed Yukon listing: ' + pending)
                city = area if pane_id == 'nav-communities' else 'Whitehorse'
                kind = 'Family day home' if pane_id == 'nav-family-day-homes' or re.search(r'\bFDH\b', pending, re.I) else 'Child-care centre'
                address = addresses[0]
                postal = re.search(r'\b[A-Z]\d[A-Z]\s?\d[A-Z]\d\b', address, re.I)
                row = record('yt', identifier(city, pending), pending, kind, '', city, 'YT', '')
                shown_address = address + ('' if re.search(r'\b' + re.escape(city) + r'\b', address, re.I) else ', ' + city) + ', YT'
                row.update(address=shown_address, postal=postal[0].upper() if postal else '',
                           area=area, phone=phones[0], capacity=int(licence[0][1]), age_range=licence[0][2],
                           official_url=source['url'] + '#' + pane_id, source_updated=updated)
                ages = row['age_range'].lower()
                row['ages'] = {key: True for key, pattern in (
                    ('infant', r'\binfants?\b'), ('toddler', r'\btoddlers?\b'),
                    ('under36', r'\b(?:infants?|toddlers?)\b'), ('preschool', r'\bpreschool\b'),
                    ('school', r'\b(?:kindergarten|school[- ]age)\b')) if re.search(pattern, ages)}
                if re.match(r'(?:p\.?o\.?\s*)?box\b', address, re.I): row['address_kind'] = 'Mailing address'
                if 'French language only' in fields: row['languages'] = 'French'
                hours = [f for f in fields if f in ('24 hours', 'Extended-hour care')]
                if hours: row['hours'] = '; '.join(hours)
                rows.append(row)
                pane_count += 1
                pending = ''
        if pending or not pane_count: raise ValueError('Incomplete Yukon directory section')
    return unique(rows), {'source_updated': updated, 'coverage_date': None}


def nt_index(html, endpoint, page_number):
    root = document(html)
    tables = list(root.walk('table', 'views-table'))
    if len(tables) != 1 or [n.text() for n in tables[0].walk('th')] != NT_HEADERS or '</table>' not in html:
        raise ValueError('NWT directory headers or table changed')
    current = [n.text() for n in root.walk('li', 'pager-current')]
    if current != [str(page_number + 1)]: raise ValueError('NWT directory page number mismatch')
    offered = {0: endpoint}
    for li in root.walk('li'):
        if not any(c.startswith('pager-') for c in li.attrs.get('class', '').split()): continue
        for a in li.walk('a'):
            url = urljoin(endpoint, a.attrs.get('href', ''))
            parts = urlsplit(url)
            qs = parse_qs(parts.query)
            if url == endpoint:
                offered[0] = endpoint
                continue
            if (parts.netloc != urlsplit(endpoint).netloc or parts.path != urlsplit(endpoint).path
                    or set(qs) != {'page'} or not re.fullmatch(r'\d+', qs['page'][0])):
                raise ValueError('Unrecognized NWT pagination link')
            offered[int(qs['page'][0])] = url
    rows = []
    for tr in tables[0].walk('tr'):
        cells = list(tr.walk('td'))
        if not cells: continue
        if len(cells) != 4: raise ValueError('NWT directory row changed')
        links = list(cells[0].walk('a'))
        if len(links) != 1: raise ValueError('NWT provider link missing')
        url = urljoin(endpoint, links[0].attrs.get('href', ''))
        # Drupal also exposes reviewed aliases such as /en/www.shinningstardayhome.ca.
        if urlsplit(url).netloc != urlsplit(endpoint).netloc or not urlsplit(url).path.startswith('/en/') or urlsplit(url).query:
            raise ValueError('Unrecognized NWT provider link')
        values = [c.text() for c in cells]
        if not all(values[:3]) or values[2] not in ('Open', 'Closed'):
            raise ValueError('Unknown NWT provider status')
        rows.append(dict(zip(('name', 'city', 'status', 'ccfr'), values), url=url))
    if not rows: raise ValueError('Empty NWT page')
    return rows, offered


NT_LEGACY = 'https://www.ece.gov.nt.ca/en/childcare'
NT_DIRECTORY = 'https://gnwt.ca/elcc/licensed-programs'
NT_TERMS = 'https://gnwt.ca/terms-use'


class NWTDirectoryMoved(RuntimeError):
    """Recognized retirement of the table. No replacement rows are accepted."""


def nt_table_page(html, endpoint, number):
    # During the December 2026 cutover different pages served different sites.
    # Require the specific successor and its directory structure. A changed
    # header, error page, new redirect or bad old table must still fail hard.
    if endpoint == NT_LEGACY and NT_DIRECTORY in html:
        root = document(html)
        canonicals = [a.attrs.get('href') for a in root.walk('link') if a.attrs.get('rel') == 'canonical']
        title = 'Licensed early learning and childcare programs directory'
        if (canonicals == [NT_DIRECTORY] and not list(root.walk('table', 'views-table'))
                and any(h.text() == title for h in root.walk('h1'))
                and any(re.fullmatch(r'/childcare-establishment/[a-z0-9-]+', a.attrs.get('href') or '')
                        for row in root.walk('div', 'views-row') for a in row.walk('a'))):
            raise NWTDirectoryMoved('The NWT directory moved. New profile identities and pagination need review.')
    return nt_index(html, endpoint, number)


def nt_inventory(source):
    endpoint = source['endpoint']
    first, offered = nt_table_page(download(endpoint).decode(), endpoint, 0)
    last = max(offered)
    if not 1 <= last <= 40: raise ValueError('Review changed NWT pagination')
    rows = list(first)
    seen = {0}
    for number in range(1, last + 1):
        if number not in offered: raise ValueError('Missing offered NWT directory page')
        page, links = nt_table_page(download(offered[number]).decode(), endpoint, number)
        if max(number, *links) != last: raise ValueError('NWT page inventory changed during collection')
        if len(page) > len(first) or (number < last and len(page) != len(first)):
            raise ValueError('Truncated NWT directory page')
        rows += page
        offered.update(links)
        seen.add(number)
    indexed = {}
    repeats = 0
    for row in rows:
        if row['url'] in indexed:
            previous = indexed[row['url']]
            if (row['url'] != NT_REPEATED_PROFILE or repeats
                    or any(row[k] != previous[k] for k in ('name', 'city', 'status'))
                    or {row['ccfr'], previous['ccfr']} != {'Yes', 'Free for families'}):
                raise ValueError('Overlapping NWT directory pages or changed duplicate')
            repeats += 1
        indexed[row['url']] = row
    return rows


def nt_profile(html, listing):
    root = document(html)
    titles = [n.text() for n in root.walk('h1') if n.attrs.get('id') != 'site-name']
    if titles != [listing['name']]: raise ValueError('NWT provider name disagrees with directory')
    def field(name, required=False):
        nodes = list(root.walk(cls='field-name-field-' + name))
        if len(nodes) > 1 or (required and not nodes): raise ValueError('Missing or duplicate NWT field: ' + name)
        items = list(nodes[0].walk(cls='field-item')) if nodes else []
        if (name == 'opt-in' and listing.get('ccfr_options') and len(items) == 2
                and sorted(n.text() for n in items) == sorted(listing['ccfr_options'])):
            return items[0].text()
        if len(items) > 1 or (required and (not items or not items[0].text())):
            raise ValueError('Missing or multiple NWT field values: ' + name)
        return items[0].text() if items else ''
    city, status, ccfr = field('location', True), field('status', True), field('opt-in')
    if (city, status) != (listing['city'], listing['status']) or ccfr not in listing.get('ccfr_options', [listing['ccfr']]):
        raise ValueError('NWT profile and inventory disagree')
    row = record('nt', identifier(listing['url']), listing['name'], field('cce-type-of-program', True),
                 field('address'), city.removesuffix(' NT'), 'NT', '')
    if city != row['city']: row['source_city'] = city
    row.update(phone=field('cce-contact-number'), email=field('contact-email'),
               official_url=listing['url'], ccfr=ccfr if not listing.get('ccfr_options') else '')
    if listing.get('ccfr_options'):
        row['ccfr_note'] = 'The directory repeats this provider with conflicting subsidy entries. Confirm fees and participation directly.'
    # Contact-name fields and inspection-report contents are deliberately not imported.
    return row


def northwest(source):
    listings = nt_inventory(source)
    indexed = {}
    for listing in listings:
        if listing['status'] != 'Open': continue
        if listing['url'] in indexed:
            indexed[listing['url']]['ccfr_options'] = [indexed[listing['url']]['ccfr'], listing['ccfr']]
        else:
            indexed[listing['url']] = dict(listing)
    opened = list(indexed.values())
    def load(row): return nt_profile(download(row['url']).decode(), row)
    with ThreadPoolExecutor(max_workers=4) as pool:
        # An intermittent transport failure should get a final chance after
        # the remaining profiles finish. Keep ordering and reject partial sets.
        pending = [pool.submit(load, row) for row in opened]
        rows = [None] * len(opened)
        missed = []
        for i, future in enumerate(pending):
            try:
                rows[i] = future.result()
            except TransientFailure:
                if len(missed) >= 2:
                    raise
                missed.append(i)
        for i in missed:
            listing = opened[i]
            rows[i] = nt_profile(download(listing['url'], retry=False).decode(), listing)
    if nt_inventory(source) != listings: raise ValueError('NWT directory changed during collection')
    return unique(rows), {'source_updated': None, 'coverage_date': None,
                          'source_rows': len(listings),
                          'duplicate_source_rows': len(listings) - len({r['url'] for r in listings}),
                          'closed_records_excluded': sum(r['status'] == 'Closed' for r in listings)}


def nu_documents(html, endpoint):
    links = {}
    for a in document(html).walk('a'):
        label = a.text()
        match = re.fullmatch(r'(Kivalliq|Kitikmeot|Qikiqtani|Iqaluit): Licensed Child Care Centres', label)
        if match:
            url = urljoin(endpoint, a.attrs.get('href', ''))
            if match[1] in links and links[match[1]] != url: raise ValueError('Ambiguous Nunavut document link')
            links[match[1]] = url
    if set(links) != {'Kivalliq', 'Kitikmeot', 'Qikiqtani', 'Iqaluit'}:
        raise ValueError('Nunavut regional document inventory changed')
    return links


def nunavut(source, reviewed=None):
    reviewed = reviewed if reviewed is not None else json.loads((ROOT / 'data/nunavut-reviewed.json').read_text())
    links = nu_documents(download(source['endpoint']).decode(), source['endpoint'])
    if links != {d['region']: d['url'] for d in reviewed['documents']}:
        raise ValueError('New Nunavut document edition: review source tables before publication')
    rows, documents = [], []
    for doc in reviewed['documents']:
        raw = download(doc['url'])
        if hashlib.sha256(raw).hexdigest() != doc['sha256']:
            raise ValueError('Changed Nunavut PDF: visually review names and contacts before publication')
        if len(doc['providers']) != doc['reviewed_rows']: raise ValueError('Nunavut reviewed row count mismatch')
        documents.append({k: doc[k] for k in ('region', 'url', 'edition', 'sha256', 'reviewed_rows')})
        for provider in doc['providers']:
            row = record('nu', identifier(doc['region'], provider['city'], provider['name']), provider['name'],
                         'Listed child-care program', provider['street'], provider['city'], 'NU', provider['postal'])
            # Nunavut's local seven-digit numbers use 867; preserve full numbers
            # supplied with another area code and retain the literal source value.
            phone = re.sub(r'(?<![\d-])(\d{3}-\d{4})(?![\d-])', r'867-\1', provider['phone'])
            row.update(phone=phone, source_phone=provider['phone'], email=provider['email'], official_url=doc['url'],
                       source_edition=doc['edition'], source_region=doc['region'])
            if doc['region'] != 'Iqaluit': row['address_kind'] = 'Mailing address'
            rows.append(row)
    if nu_documents(download(source['endpoint']).decode(), source['endpoint']) != links:
        raise ValueError('Nunavut document inventory changed during collection')
    return unique(rows), {'source_updated': None, 'coverage_date': None, 'documents': documents}


def collect_source(source):
    try:
        # Keep the legacy capture's source identity intact. Only a transport
        # failure at its old terms URL permits using the reviewed successor.
        try:
            terms = document(download(source['licence_url']).decode()).text()
        except SourceUnavailable:
            if source['id'] != 'nt' or source['licence_url'] != 'https://www.gov.nt.ca/terms':
                raise
            terms = document(download(NT_TERMS).decode()).text()
    except SourceUnavailable as error:
        raise PermissionPageUnavailable(str(error)) from error
    if PERMISSIONS[source['id']] not in terms:
        raise ValueError('Territorial copyright permission changed: ' + source['id'])
    attribution = source['attribution']
    if source['id'] == 'yt':
        match = re.search(r'© Government of Yukon (\d{4})', terms)
        if not match: raise ValueError('Yukon copyright acknowledgement missing')
        attribution = match[0] + '. Independent reproduction; not an official version.'
        raw = download(source['endpoint']).decode()
        rows, details = yukon(raw, source)
        if yukon(download(source['endpoint']).decode(), source) != (rows, details):
            raise ValueError('Yukon directory changed during collection')
    elif source['id'] == 'nt' and source['endpoint'] == NT_DIRECTORY:
        from gnwt import northwest as verified_directory
        rows, details = verified_directory(source, download)
    elif source['id'] == 'nt': rows, details = northwest(source)
    elif source['id'] == 'nu': rows, details = nunavut(source)
    else: raise ValueError('Unknown territorial adapter')
    if len(rows) < source['minimum_records']: raise ValueError('Incomplete territorial directory')
    return rows, {**source, **details, 'attribution': attribution, 'record_count': len(rows)}
