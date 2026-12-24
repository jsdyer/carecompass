"""Check the current timetable against its exact GTFS archive before joining public points."""
import csv
from datetime import date, datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from zipfile import ZipFile

TARGET = Path(__file__).resolve().parents[1] / 'web/data/boarding-stops.json'
INDEX = 'https://coolcode.ca/transitreceipt/data/world/translink/index.json'
SOURCE = 'https://gtfs-static.translink.ca/gtfs/google_transit.zip'
NOTICE = ('Route and arrival data used in this product or service is provided by permission of TransLink. '
          'TransLink assumes no responsibility for the accuracy or currency of the Data used in this product or service.')


def require(ok):
    if not ok:
        raise ValueError('Boarding stops do not match the verified public timetable')


def digest(doc):
    fields = ['source', 'version', 'sha256', 'through', 'checked', 'count', 'stops']
    return sha256(json.dumps([doc[f] for f in fields], ensure_ascii=False,
                             allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def validate(doc):
    require(doc['count'] == len(doc['stops']) >= 6000 and doc['source_notice'] == NOTICE
            and doc['source'] == SOURCE and doc['version'] and re.fullmatch('[a-f0-9]{64}', doc['sha256'])
            and doc['digest'] == digest(doc))
    stamp = datetime.fromisoformat(doc['checked'].replace('Z', '+00:00'))
    require(stamp.tzinfo is not None and date.fromisoformat(doc['through']) >=
            stamp.astimezone(ZoneInfo('America/Vancouver')).date())
    ids, codes = set(), set()
    for key, code, name, lat, lon in doc['stops']:
        require(re.fullmatch('[0-9]+', key) and key not in ids and code not in codes
                and re.fullmatch('[0-9]{5}', code) and isinstance(name, str) and name.strip()
                and type(lat) is int and type(lon) is int and 48_000_000 < lat < 50_000_000 and -124_000_000 < lon < -121_000_000)
        ids.add(key)
        codes.add(code)


def read_table(archive, name, limit):
    require(archive.namelist().count(name) == 1 and archive.getinfo(name).file_size < limit)
    with archive.open(name) as f:
        rows = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig', newline=''), strict=True)
        require(rows.fieldnames and len(rows.fieldnames) == len(set(rows.fieldnames)))
        for row in rows:
            require(None not in row and None not in row.values())
            yield row


def require_service(archive, days):
    weekdays = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')
    active = {day: set() for day in days}
    if 'calendar.txt' in archive.namelist():
        seen = set()
        for row in read_table(archive, 'calendar.txt', 2_000_000):
            key = row['service_id']
            first, last = date.fromisoformat(row['start_date']), date.fromisoformat(row['end_date'])
            require(key and key not in seen and first <= last and all(row[d] in ('0', '1') for d in weekdays))
            seen.add(key)
            for day in days:
                if first <= day <= last and row[weekdays[day.weekday()]] == '1':
                    active[day].add(key)
    if 'calendar_dates.txt' in archive.namelist():
        overrides = set()
        for row in read_table(archive, 'calendar_dates.txt', 5_000_000):
            key, day, kind = row['service_id'], date.fromisoformat(row['date']), row['exception_type']
            require(key and kind in ('1', '2') and (key, day) not in overrides)
            overrides.add((key, day))
            if day in active:
                if kind == '1':
                    active[day].add(key)
                else:
                    active[day].discard(key)
    require(all(active.values()))


def compile_index(index, raw, now):
    require(index['source'] == SOURCE and index['source_notice'] == NOTICE
            and sha256(raw).hexdigest() == index['sha256'] and index['timezone'] in ('America/Vancouver', 'Etc/GMT+7'))
    with ZipFile(io.BytesIO(raw)) as z:
        days = [date.fromisoformat(d) for d in index['days']]
        require(days == sorted(set(days)) and now.astimezone(ZoneInfo(index['timezone'])).date() in days)
        if 'feed_info.txt' in z.namelist():
            feed, = read_table(z, 'feed_info.txt', 10_000)
            require(index['version'] == feed['feed_version']
                    and date.fromisoformat(feed['feed_start_date']) <= days[0] <= days[-1]
                    <= date.fromisoformat(feed['feed_end_date']))
        else:
            # The hash still identifies the exact ZIP. Check the window independently
            # against the service calendar, including holiday and signup exceptions.
            require(index['version'] == 'unversioned')
            require_service(z, days)
        require(z.namelist().count('stops.txt') == 1 and z.getinfo('stops.txt').file_size < 12_000_000)
        with z.open('stops.txt') as f:
            table = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig', newline=''), strict=True)
            require(len(table.fieldnames) == len(set(table.fieldnames)))
            points = {}
            for r in table:
                key = r['stop_id']
                require(key and key not in points and None not in r and None not in r.values())
                points[key] = r
    rows = []
    for key, (code, name, routes) in sorted(index['stops'].items()):
        r = points[key]
        require(r['location_type'] in ('', '0') and r['stop_code'].strip() == code
                and r['stop_name'].strip() == name and routes and all(line in index['routes'] for line in routes))
        rows.append([key, code, name, round(float(r['stop_lat']) * 10**6), round(float(r['stop_lon']) * 10**6)])
    doc = dict(source=SOURCE, source_notice=NOTICE, checked=now.isoformat(timespec='seconds').replace('+00:00', 'Z'),
               version=index['version'], sha256=index['sha256'], through=max(index['days']), stops=rows, count=len(rows))
    doc['digest'] = digest(doc)
    validate(doc)
    return doc


def fetch(url, limit):
    with urlopen(Request(url, headers={'User-Agent':'CoolCode Care Compass public stop index'}), timeout=60) as response:
        data = response.read(limit + 1)
    require(0 < len(data) <= limit)
    return data


def refresh(path=TARGET):
    old = json.loads(path.read_text()) if path.exists() else None
    if old:
        validate(old)
    try:
        index = json.loads(fetch(INDEX, 3_000_000))
        require(index['source'] == SOURCE and index['source_notice'] == NOTICE)
        doc = compile_index(index, fetch(SOURCE, 50_000_000), datetime.now(timezone.utc))
        if old:
            require(doc['through'] >= old['through'] and doc['count'] > old['count'] * .85
                    and doc['checked'] >= old['checked'])
    except Exception as error:
        if not old:
            raise
        print(f"::warning::Keeping verified boarding stops from {old['checked']} ({type(error).__name__}).")
        return False
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')) + '\n')
    tmp.replace(path)
    print('Verified', doc['count'], 'boarding stops for', doc['version'])
    return True


if __name__ == '__main__':
    refresh()
