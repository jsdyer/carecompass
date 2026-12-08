"""Collect named NL child-care centres without importing family-home aggregates."""
from html.parser import HTMLParser
import json
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from refresh import clean, coordinates
from west_central import record


HEADERS = ['Name', 'Community', 'Contact Name', 'Contact', 'Street Address', 'Operating Grant', '']
PERMISSION = ('government hereby grants permission for the information of this web site '
              'to be used by the public and non-government organizations')


def download(endpoint):
    request = Request(endpoint, headers={'User-Agent': 'CoolCode CareCompass/1.0 (+https://coolcode.ca/carecompass/)'})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:
                data = response.read(8_000_001)
            if len(data) > 8_000_000:
                raise ValueError('NL directory exceeds response budget')
            return data.decode('utf-8')
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(2 ** (attempt + 1))


class Directory(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.table = None
        self.row = None
        self.cell = None
        self.option = None
        self.page_sizes = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'table' and 'list' in attrs.get('class', '').split():
            if self.table is not None:
                raise ValueError('Nested NL directory table')
            self.table = []
        elif tag == 'tr' and self.table is not None:
            self.row = []
        elif tag in ('td', 'th') and self.row is not None:
            self.cell = {'text': [], 'links': []}
        elif tag == 'a' and self.cell is not None:
            self.cell['links'].append(attrs.get('href', ''))
        elif tag == 'option' and attrs.get('url'):
            self.option = {'url': attrs['url'], 'text': []}

    def handle_data(self, value):
        self.text.append(value)
        if self.cell is not None:
            self.cell['text'].append(value)
        if self.option is not None:
            self.option['text'].append(value)

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.cell['text'] = clean(' '.join(self.cell['text']))
            self.row.append(self.cell)
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.table.append(self.row)
            self.row = None
        elif tag == 'table' and self.table is not None:
            self.tables.append(self.table)
            self.table = None
        elif tag == 'option' and self.option is not None:
            label = clean(''.join(self.option['text']))
            if label.isascii() and label.isdigit():
                self.page_sizes.append((int(label), self.option['url']))
            self.option = None


def directory_page(html):
    page = Directory()
    page.feed(html)
    if len(page.tables) != 1 or page.table is not None or page.row is not None or page.cell is not None:
        raise ValueError('Incomplete NL directory table')
    rows = page.tables[0]
    if not rows or [cell['text'] for cell in rows[0]] != HEADERS:
        raise ValueError('NL directory columns changed')
    counts = re.findall(r'Records\s+(\d+)\s*-\s*(\d+)\s+of\s+(\d+)', ' '.join(page.text))
    if len(counts) != 1:
        raise ValueError('NL directory count unavailable')
    start, end, total = map(int, counts[0])
    if start != 1 or end < start or end > total or len(rows) - 1 != end:
        raise ValueError('NL directory row count mismatch')
    result = {}
    for cells in rows[1:]:
        if len(cells) != len(HEADERS):
            raise ValueError('Incomplete NL directory row')
        details = [re.fullmatch(r'/public/ccr/details\?id=(\d+)', href) for href in cells[6]['links']]
        details = [match[1] for match in details if match]
        if len(details) != 1 or details[0] in result:
            raise ValueError('Invalid or duplicate NL centre ID')
        if not all(cells[i]['text'] for i in (0, 1)):
            raise ValueError('Missing NL centre name or community')
        if cells[5]['text'] not in ('Yes', 'No'):
            raise ValueError('Unknown NL Operating Grant value')
        emails = [href[7:] for href in cells[3]['links'] if href.startswith('mailto:')]
        if len(emails) > 1 or any(not re.fullmatch(r'[^\s<>@?]+@[^\s<>@?]+\.[^\s<>@?]+', email) for email in emails):
            raise ValueError('Unexpected NL contact email')
        result[details[0]] = {
            'name': cells[0]['text'], 'city': cells[1]['text'], 'street': cells[4]['text'],
            'email': emails[0] if emails else '', 'operating_grant': cells[5]['text'] == 'Yes',
        }
    return page, total, result


def full_directory(html, source):
    page, total, rows = directory_page(html)
    if len(rows) == total:
        return source['listing_url'], total, rows
    choices = [(size, path) for size, path in page.page_sizes if total <= size <= 10000]
    if not choices:
        raise ValueError('NL complete directory exceeds offered page size; review pagination')
    _, path = min(choices)
    endpoint = urljoin(source['listing_url'], path)
    target, origin = urlsplit(endpoint), urlsplit(source['listing_url'])
    if target.scheme != 'https' or target.netloc != origin.netloc or target.path != '/public/ccr/childcare/':
        raise ValueError('Unexpected NL directory pagination link')
    _, complete_count, complete = directory_page(download(endpoint))
    if complete_count != total or len(complete) != total or any(complete.get(k) != v for k, v in rows.items()):
        raise ValueError('NL directory incomplete or changed during collection')
    return endpoint, total, complete


class MapDescription(HTMLParser):
    def __init__(self):
        super().__init__()
        self.heading = []
        self.lines = []
        self.in_heading = False
        self.in_paragraph = False
        self.paragraphs = 0
        self.buffer = []

    def line(self):
        self.lines.append(clean(''.join(self.buffer)))
        self.buffer = []

    def handle_starttag(self, tag, attrs):
        if tag == 'h3':
            self.in_heading = True
        elif tag == 'p':
            self.in_paragraph = True
            self.paragraphs += 1
        elif tag == 'br' and self.in_paragraph:
            self.line()

    def handle_data(self, value):
        if self.in_heading:
            self.heading.append(value)
        if self.in_paragraph:
            self.buffer.append(value)

    def handle_endtag(self, tag):
        if tag == 'h3':
            self.in_heading = False
        elif tag == 'p' and self.in_paragraph:
            self.line()
            self.in_paragraph = False


def months(value):
    match = re.fullmatch(r'(?:(\d+) years?(?:, )?)?(?:(\d+) months?)?', value)
    if not match or not any(match.groups()):
        raise ValueError('Unrecognized NL age range')
    years, remainder = match.groups()
    if years and remainder and int(remainder) > 11:
        raise ValueError('Invalid NL month component')
    result = int(years or 0) * 12 + int(remainder or 0)
    if result > 18 * 12:
        raise ValueError('NL child-care age exceeds reviewed range')
    return result


def centre(row, listing, source):
    identifier = str(row.get('id', ''))
    if not re.fullmatch(r'\d+', identifier):
        raise ValueError('Invalid NL map centre ID')
    detail = MapDescription()
    detail.feed(row['descr'])
    # When the directory omits the street, the map may omit its line too.
    # The regular comparison below still requires the same community and name.
    if not listing['street'] and len(detail.lines) == 4:
        detail.lines.insert(2, '')
    if detail.paragraphs != 1 or len(detail.lines) != 5 or detail.in_paragraph:
        raise ValueError('NL map description changed')
    age, contact, street, city, phone = detail.lines
    if (clean(row['title']) != listing['name'] or clean(''.join(detail.heading)) != listing['name']
            or street != listing['street'] or city != listing['city'] or not contact.startswith('Contact:')):
        raise ValueError('NL map and directory identities disagree')
    match = re.fullmatch(r'\(Ages (.+) to (.+)\)', age)
    if not match:
        raise ValueError('NL map age range missing')
    lower, upper = (months(value) for value in match.groups())
    if lower > upper:
        raise ValueError('Reversed NL age range')
    result = record('nl', identifier, listing['name'], 'Child care centre', street, city, 'NL', '')
    result.update(phone=phone, email=listing['email'], operating_grant=listing['operating_grant'],
                  age_range=age[1:-1], age_months={'minimum': lower, 'maximum': upper},
                  ages={'under36': lower < 36}, coordinates=coordinates(row.get('lon'), row.get('lat')),
                  official_url=urljoin(source['endpoint'], '/public/ccr/details?id=' + identifier))
    if not street:
        result.update(address_kind='Community only. No street address is listed', coordinates=None)
    return result


def map_centres(html):
    matches = list(re.finditer(r'\bvar provider_locations\s*=\s*', html))
    if len(matches) != 1:
        raise ValueError('NL centre map array unavailable')
    tail = html[matches[0].end():]
    rows, end = json.JSONDecoder().raw_decode(tail)
    if not re.match(r'\s*(?:;|var\s+frc_locations\s*=)', tail[end:]) or not isinstance(rows, list) or not rows:
        raise ValueError('Incomplete NL map array')
    ids = [str(row.get('id', '')) for row in rows]
    if any(not re.fullmatch(r'\d+', value) for value in ids) or len(set(ids)) != len(ids):
        raise ValueError('Invalid or duplicate NL map centre ID')
    return rows


def collect_source(source):
    permission = Directory()
    permission.feed(download(source['licence_metadata']))
    if PERMISSION not in clean(' '.join(permission.text)).casefold():
        raise ValueError('Review NL reuse permission before collecting')
    endpoint, total, listings = full_directory(download(source['listing_url']), source)
    if total < source['minimum_records']:
        raise ValueError('Incomplete NL directory')
    mapped = map_centres(download(source['endpoint']))
    if {row['id'] for row in mapped} != set(listings):
        raise ValueError('NL named-centre inventory differs between list and map')
    records = [centre(row, listings[row['id']], source) for row in mapped]
    _, final_total, final_listings = directory_page(download(endpoint))
    if final_total != total or final_listings != listings:
        raise ValueError('NL centre inventory changed during collection')
    return records, {**source, 'record_count': len(records), 'source_record_count': total,
                     'source_updated': None, 'coverage_date': None}
