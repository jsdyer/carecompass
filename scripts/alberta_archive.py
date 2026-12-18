"""Build a separate, manually reviewed Alberta archive from pinned provincial releases."""
from collections import Counter, defaultdict
import csv
from datetime import date, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile

from alberta_inspections import encode, identity
from west_central import download, xlsx_rows

ROOT = Path(__file__).resolve().parents[1]
PATH = 'alberta-history/'
CONFIG = ROOT / 'data/alberta-archive.json'
OUTPUT = ROOT / 'web' / PATH / 'data'


def clean(s):
    s = s.strip()
    return '' if s.lower() in ('-', 'null', 'n/a') else s


@lru_cache(maxsize=10000)
def parse_day(s):
    if not s:
        return ''
    if re.fullmatch(r'\d{5}', s):
        return (date(1899, 12, 30) + timedelta(days=int(s))).isoformat()
    if '/' in s:
        return datetime.strptime(s, '%m/%d/%Y').date().isoformat()
    return date.fromisoformat(s).isoformat()


def rows(raw):
    if raw.startswith(b'PK'):
        # June 2017 has a .csv resource name but contains a single XLSX sheet.
        source = xlsx_rows(raw, {'Program ID', 'Program Name', 'Capacity', 'Inspection Date'})
        first = next(source)
        yield list(first)
        yield list(first.values())
        for row in source:
            yield list(row.values())
    else:
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('cp1252')
        yield from csv.reader(io.StringIO(text, newline=''), strict=True)


def quarter(edition):
    y, m = map(int, edition.split('-'))
    if m not in (3, 6, 9, 12):
        raise ValueError('Expected quarter end')
    return y * 4 + m // 3


def window(edition):
    y, m = divmod(quarter(edition) * 3 - 18, 12)
    return f'{y}-{m + 1:02d}', edition


def parse(raw, edition):
    stream = rows(raw)
    header = next(stream)
    old = edition < '2021'
    d = header.index('Inspection Date' if 'Inspection Date' in header else 'Inspection_Date')
    cap = header.index('Space' if 'Space' in header else 'Capacity')
    if d not in ((8, 9) if old else (11,)) or cap not in ((6, 7) if old else (10,)):
        raise ValueError('Unexpected Alberta columns')
    first, last = window(edition)
    for line, row in enumerate(stream, 2):
        if not any(v.strip() for v in row):
            continue
        if len(row) != len(header):
            raise ValueError(f'{edition} row {line} width')
        r = [clean(v) for v in row]
        ident = r[0].lower()
        if not re.fullmatch(r'[0-9a-f]{32}|noid[a-z0-9]{27}', ident):
            raise ValueError(f'{edition} row {line} identifier')
        name, street, city, postal = r[2:6] if old else r[1:5]
        kind = r[1 if old else 6]
        places = int(r[cap]) if r[cap].isdigit() else None
        if not kind or (places is None and r[cap]):
            raise ValueError(f'{edition} row {line} listing')
        when, reason, finding = parse_day(r[d]), r[d+1], r[d+2]
        schedule = r[d+3] if old else ''
        # The headings in September 2020 are transposed. The actual schedules
        # and section citations change places for this one release.
        if edition == '2020-09':
            finding, schedule = schedule, finding
        if finding.upper().startswith('SCHEDULE '):
            raise ValueError(f'{edition} check schedule column')
        action = r[d+4 if old else d+3]
        follow = parse_day(r[d+5 if old else d+4])
        review = edition == '2020-12'
        fields = (reason, finding, schedule, action, '' if review else follow, follow if review else '')
        if (when and not first <= when[:7] <= last) or (not when and any(fields)):
            raise ValueError(f'{edition} row {line} inspection window')
        yield ident, (name, street, city, postal), kind, places, when, fields


def key_for(era, ident, signature):
    return sha256(encode([era, ident, signature])).hexdigest()[:16]


def signature_of(name, street, city, postal):
    address = ', '.join(v for v in (street, city, 'AB', postal) if v)
    return identity(name, address)


def collect(raw, edition):
    listings = {}
    for ident, details, kind, cap, when, fields in parse(raw, edition):
        names, kinds, places, inspections = listings.setdefault(ident, (set(), set(), set(), defaultdict(Counter)))
        names.add(details)
        kinds.add(kind)
        places.add(cap)
        inspections[when][fields] += 1
    return listings


def single(values, default=None):
    return next(iter(values)) if len(values) == 1 else default


def add_edition(meta, i, raw, profiles, histories, codes):
    ed = meta['editions'][i]
    month = ed['month']
    era = int(month >= '2021')
    listings = collect(raw, month)
    totals = Counter(programs=len(listings), rows=0, dated=0, findings=0, undated=0,
                     mixed=0, contested=0, withheldRows=0)
    for ident, (names, kinds, capacities, dates) in sorted(listings.items()):
        name, street, city, postal = min(names)
        signatures = {signature_of(*details) for details in names}
        mixed = len(signatures) != 1 or len(kinds) > 1 or not (name and street and city)
        # Never reconstruct NOID placeholders or join ambiguous IDs to other releases.
        isolated = mixed or ident.startswith('noid')
        stamp = month if isolated else single(signatures)
        key = key_for(era, ident, stamp)
        if mixed:
            totals['mixed'] += 1
            name = 'Multiple or incomplete listing details'
            city = single({item[2].upper() for item in names}, '')
        if len(capacities) > 1:
            totals['contested'] += 1
        profile = profiles[era].setdefault(key, [key, ident, name, city.upper(), isolated, mixed, []])
        if profile[1] != ident or (profile[-1] and profile[-1][-1][0] >= i):
            raise ValueError('Conflicting archive keys')
        undated = sum(dates.pop('', {}).values())
        count = undated + sum(sum(v.values()) for v in dates.values())
        findings = sum(any(row[1] for row in counts) for counts in dates.values())
        totals.update(rows=count, dated=len(dates), findings=findings, undated=undated)
        kind = single(kinds, 'Multiple types')
        kind_id = meta['types'].setdefault(kind, len(meta['types']))
        profile[-1].append([i, kind_id, single(capacities), len(dates), findings, undated, count, len(capacities) > 1])
        if mixed:
            totals['withheldRows'] += count
            continue
        for day, counts in dates.items():
            # Exact normalized row multisets retain both duplicates and corrections.
            versions = histories[key][day]
            version = tuple((*[codes.setdefault(s, len(codes)) for s in fields[:4]], *fields[4:], n)
                            for fields, n in sorted(counts.items()))
            versions[version].append(i)
    ed.update(totals)


def write(path, value):
    path.write_bytes(encode(value) + b'\n')


def compare_editions(editions, profiles, histories):
    """Partition dates in each later edition, never infer a number of visits."""
    pairs = {}
    for i in range(1, len(editions)):
        earlier, later = editions[i-1:i+1]
        if (earlier.get('gap') or later.get('gap') or
                (earlier['month'] < '2021') != (later['month'] < '2021')):
            continue
        if quarter(later['month']) != quarter(earlier['month']) + 1:
            raise ValueError('Only compare adjacent quarters')
        pairs[i] = dict(earlier=earlier['month'], shared=0, revised=0, after=0, unmatched=0, excluded=0)
    for era in profiles:
        for key, profile in era.items():
            if profile[4]:  # Placeholder ID or no reliable program identity
                for i, _, _, n, *_ in profile[-1]:
                    if i in pairs:
                        pairs[i]['excluded'] += n
                continue
            for day, versions in histories.get(key, {}).items():
                by_edition = {}
                for version, indices in versions.items():
                    findings = Counter()
                    for row in version:
                        if row[1]:
                            findings[row[1]] += row[-1]
                    for i in indices:
                        if i in by_edition:
                            raise ValueError('Two versions for one program-date and edition')
                        by_edition[i] = findings
                for i, findings in by_edition.items():
                    if i not in pairs:
                        continue
                    pair = pairs[i]
                    if i-1 in by_edition:
                        pair['shared'] += 1
                        pair['revised'] += int(findings != by_edition[i-1])
                    elif day[:7] > pair['earlier']:
                        pair['after'] += 1
                    else:
                        pair['unmatched'] += 1
    for i, pair in pairs.items():
        if (sum(pair[k] for k in ('shared', 'after', 'unmatched', 'excluded')) != editions[i]['dated']
                or pair['shared'] > editions[i-1]['dated'] or pair['revised'] > pair['shared']):
            raise ValueError('Invalid Alberta overlap counts')
        editions[i]['overlap'] = pair


def compile_archive(cache, target, config):
    meta = dict(reviewed=config['reviewed'], usage=config['usage'], editions=[], types={})
    profiles = [{}, {}]
    histories = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    codes = {'': 0}
    for i, (month, source) in enumerate(config['editions'].items()):
        if i and quarter(month) != quarter(meta['editions'][-1]['month']) + 1:
            raise ValueError('Declare every gap explicitly')
        meta['editions'].append(dict(month=month, **source))
        if source.get('gap'):
            if 'sha256' in source:
                raise ValueError('Unresolved gap with data')
            continue
        if not source['url'].startswith('https://open.alberta.ca/dataset/'):
            raise ValueError('Only reviewed Alberta downloads are allowed')
        file = cache / (month + '.csv')
        raw = file.read_bytes() if file.is_file() else download(source['url'])
        if sha256(raw).hexdigest() != source['sha256']:
            raise ValueError(f'Review changed provincial edition {month}')
        if not file.exists():
            file.write_bytes(raw)
        add_edition(meta, i, raw, profiles, histories, codes)
        print(month, meta['editions'][-1]['rows'], flush=True)
    compare_editions(meta['editions'], profiles, histories)
    meta['types'] = list(meta['types'])
    meta['labels'] = list(codes)
    for era, items in enumerate(profiles):
        write(target / f'list-{era}.json', list(items.values()))
    parts = defaultdict(dict)
    for key, history in histories.items():
        parts[key[:2]][key] = [[day, [[editions, rows] for rows, editions in versions.items()]]
                               for day, versions in sorted(history.items(), reverse=True)]
    for prefix, part in parts.items():
        write(target / f'dates-{prefix}.json', part)
    write(target / 'manifest.json', meta)


def attach_links(capture, folder):
    """Link only fully matched published directory entries in an archived quarter."""
    source = next((s for s in capture['sources'] if s['id'] == 'ab'), None)
    if not source:
        return
    manifest = json.loads((folder / 'manifest.json').read_text())
    edition = source['coverage_date'][:7]
    index = next((i for i, e in enumerate(manifest['editions']) if e['month'] == edition), None)
    if index is None:
        return
    keys = {p[0] for p in json.loads((folder / 'list-1.json').read_text())
            if not p[4] and any(row[0] == index for row in p[-1])}
    for row in capture['facilities']:
        if row['source'] == 'ab':
            key = key_for(1, row['id'][3:], identity(row['name'], row['address']))
            if key in keys:
                row['ab_archive'] = key


if __name__ == '__main__':
    cache = Path(sys.argv[1])
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUTPUT.parent) as temp:
        stage = Path(temp)
        compile_archive(cache, stage, json.loads(CONFIG.read_text()))
        OUTPUT.mkdir(exist_ok=True)
        shutil.copytree(stage, OUTPUT, dirs_exist_ok=True)
        for file in OUTPUT.glob('*.json'):
            if not (stage / file.name).is_file():
                file.unlink()
