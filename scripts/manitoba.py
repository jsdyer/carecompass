"""Collect the public Manitoba finder while applying its display privacy flags."""
from html import unescape
from html.parser import HTMLParser
from http.cookiejar import CookieJar
import json
import re
from urllib.request import HTTPCookieProcessor, Request, build_opener

from directory_http import download_directory
from refresh import bc_any_flag, clean, coordinates, url
from west_central import download, record


class VerificationToken(HTMLParser):
    def __init__(self):
        super().__init__()
        self.value = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'input' and attrs.get('name') == '__RequestVerificationToken':
            self.value = attrs.get('value')


class Finder:
    def __init__(self, source):
        self.source = source
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
        page = self.request(source['url']).decode('utf-8')
        token = VerificationToken()
        token.feed(page)
        if not token.value:
            raise ValueError('Manitoba public finder token missing')
        self.token = token.value

    def request(self, endpoint, payload=None):
        headers = {'User-Agent': 'CoolCode CareCompass/1.0 (+https://coolcode.ca/carecompass/)'}
        data = None
        if payload is not None:
            headers.update({'Content-Type': 'application/json', 'RequestVerificationToken': self.token})
            data = json.dumps(payload).encode('utf-8')
        return download_directory(Request(endpoint, data=data, headers=headers), self.opener.open, 25_000_000)

    def page(self, number):
        # These are the public finder's initial, unfiltered type selections.
        return json.loads(self.request(self.source['endpoint'], {
            'currentPage': number, 'searchValue': '', 'sortValue': 'Facility Name - Ascending',
            'isTypeCenter': True, 'isTypeNursery': True, 'isTypeHome': True,
        }))


def public_text(value):
    # The finder contains repeatedly encoded ampersands in names and localities.
    value = str(value or '')
    for _ in range(8):
        decoded = unescape(value)
        if decoded == value:
            break
        value = decoded
    return clean(value)


def public_record(row, source):
    for field in ('anonymizeName', 'hideLocation', 'isOpen'):
        if type(row.get(field)) is not bool:
            raise ValueError('Missing Manitoba display flag: ' + field)
    identifier = str(row.get('facilityIdNumber') or '')
    if not re.fullmatch(r'[A-Za-z0-9-]+', identifier):
        raise ValueError('Invalid Manitoba facility identifier')
    kind = {'HOME': 'Family or group child care home', 'CENTER': 'Child care centre',
            'CENTRE': 'Child care centre', 'NURSERY': 'Nursery school'}.get(row.get('facilityType', {}).get('type'))
    if not kind:
        raise ValueError('Unknown Manitoba facility type')
    address = row.get('facilityAddress') or {}
    # The finder displays only a postal prefix for a hidden location. Neither the
    # supplied street/locality nor its map point belongs in our published capture.
    hidden = row['hideLocation']
    postal = public_text(address.get('postalCode'))
    name = 'Home-based provider' if row['anonymizeName'] else public_text(row.get('name'))
    result = record('mb', identifier, name, kind,
                    '' if hidden else public_text(address.get('address')),
                    '' if hidden else public_text(address.get('city')), 'MB',
                    postal[:3] if hidden else postal)
    if hidden:
        result['address'] = 'Postal area ' + postal[:3] if postal else 'Location withheld by provider'
    else:
        result['coordinates'] = coordinates(row.get('longitude'), row.get('latitude'))
    result['location_withheld'] = hidden
    result['name_withheld'] = row['anonymizeName']
    result['phone'] = public_text(row.get('phoneNumber'))
    result['email'] = public_text(row.get('email'))
    result['website'] = url(row.get('webSite'))
    result['official_url'] = source['url'].rstrip('/') + '/en/Facility?childCareFacilityId=' + identifier
    language = (row.get('languageType') or {}).get('language')
    languages = {'English Only': 'English', 'French Only': 'French', 'French and English': 'Bilingual',
                 'English and French': 'Bilingual', 'Both': 'Bilingual'}
    if language and language not in languages:
        raise ValueError('Unknown Manitoba language category: ' + language)
    result['languages'] = languages.get(language, '')
    def boolean(field):
        value = row.get(field)
        if value is not None and type(value) is not bool:
            raise ValueError('Unknown Manitoba care flag: ' + field)
        return value
    infant = boolean('careTypeInfant')
    nursery = boolean('careTypeNursery')
    preschool = boolean('careTypePreschool')
    school = boolean('careTypeSchoolAge')
    result['ages'] = {'infant': infant, 'under36': True if infant else None,
                      'preschool': bc_any_flag([nursery, preschool]), 'school': school}
    result['age_range'] = 'Source groups: infant 0–2, nursery/preschool 2–6, school age 6–12'
    result['programs'] = {'preschool': nursery, 'school': school}
    availability = row.get('availability') or {}
    for key, field in [('weekday', 'openWeekdays'), ('weekend', 'openWeekends'), ('overnight', 'openOvernight')]:
        value = availability.get(field)
        if value is not None and type(value) is not bool:
            raise ValueError('Unknown Manitoba operating flag: ' + field)
        result['operating'][key] = value
    # "Evenings" has no stated 7 p.m. cutoff. The maximum age-group capacities
    # can overlap, and the general edit date does not date a vacancy report.
    return result


class ShortInventory(ValueError):
    """Well-formed finder pages with insufficient coverage for publication."""

    def __init__(self, count, minimum, records, *, reason=None):
        super().__init__(reason or f'Manitoba finder returned {count} records, below the required {minimum}')
        self.reported = count
        self.open_ids = frozenset(row['id'] for row in records)

    def groups(self, retained):
        """Count matches by the earlier public category, without saving partial provider details."""
        groups = {}
        for row in retained:
            kind = row.get('type')
            if not kind:
                return []
            counts = groups.setdefault(kind, {'type': kind, 'saved': 0, 'matched': 0})
            counts['saved'] += 1
            counts['matched'] += int(row['id'] in self.open_ids)
        return [groups[key] for key in sorted(groups)]

    def comparison(self, retained):
        # Count the intersection, never infer absence from a difference in totals.
        # No partial provider rows or identifiers go into either public file.
        matched = self.open_ids.intersection(row['id'] for row in retained)
        return {'reported': self.reported, 'open': len(self.open_ids), 'matched': len(matched)}


def check_overlap(records, detail, previous):
    """A partial recovery can clear the minimum while still missing many licensed providers."""
    if not previous or len(records) < detail['minimum_records']:
        return  # The existing open-record minimum still rejects undersized imports.
    old_ids = {row['id'] for row in previous['facilities'] if row['source'] == 'mb'}
    matched = len(old_ids.intersection(row['id'] for row in records))
    # Apply the site's 20% loss rule to the previous directory's IDs. Additional
    # providers cannot make up for missing ones. Ordinary turnover is allowed.
    if len(old_ids) >= 10 and 5 * (len(old_ids) - matched) >= len(old_ids):
        raise ShortInventory(detail['source_record_count'], detail['minimum_records'], records,
                             reason=f'Manitoba finder matched only {matched} of {len(old_ids)} earlier operating IDs')


def collect_pages(source, fetch):
    first = fetch(1)
    count, size, pages = (first.get(k) for k in ('recordCount', 'pageLength', 'pageCount'))
    if (any(type(n) is not int for n in (count, size, pages)) or size < 1
            or count < 1 or not 1 <= pages <= 500
            or pages != (count + size - 1) // size):
        raise ValueError('Invalid Manitoba page inventory')
    records, seen, closed, withheld = [], set(), 0, 0
    first_ids = None
    for number in range(1, pages + 1):
        if number == 1 or number % 10 == 0:
            print(f'Manitoba directory page {number} of {pages}', flush=True)
        page = first if number == 1 else fetch(number)
        header = tuple(page.get(k) for k in ('recordCount', 'pageLength', 'pageCount', 'currentPage'))
        if any(type(v) is not int for v in header) or header != (count, size, pages, number):
            raise ValueError('Manitoba inventory changed during collection')
        rows = page.get('childCareFacilities', [])
        if not isinstance(rows, list) or len(rows) != min(size, count - (number - 1) * size):
            raise ValueError('Incomplete Manitoba result page')
        page_ids = []
        for row in rows:
            normalized = public_record(row, source)
            if not normalized.get('name'):
                raise ValueError('Missing Manitoba facility name')
            if normalized['id'] in seen:
                raise ValueError('Duplicate Manitoba facility across pages')
            seen.add(normalized['id'])
            page_ids.append(row['facilityIdNumber'])
            if not row['isOpen']:
                closed += 1
                continue
            withheld += int(normalized['location_withheld'])
            records.append(normalized)
        if number == 1:
            first_ids = page_ids
    again = fetch(1)
    header = tuple(again.get(k) for k in ('recordCount', 'pageLength', 'pageCount', 'currentPage'))
    if (any(type(v) is not int for v in header) or header != (count, size, pages, 1)
            or [r['facilityIdNumber'] for r in again.get('childCareFacilities', [])] != first_ids):
        raise ValueError('Manitoba inventory changed during collection')
    # A shrinking finder can still return well-formed pages. Never combine these
    # rows with the baseline or advance its verification date.
    if count < source['minimum_records']:
        raise ShortInventory(count, source['minimum_records'], records)
    detail = {**source, 'record_count': len(records), 'source_record_count': count,
              'closed_records_excluded': closed, 'locations_withheld': withheld,
              'source_updated': None, 'coverage_date': None}
    return records, detail


def collect_source(source):
    licence_page = download(source['licence_metadata'])
    if b'OpenMB-Information-Data-Use-Licence.pdf' not in licence_page:
        raise ValueError('Manitoba reuse terms changed')
    return collect_pages(source, Finder(source).page)
