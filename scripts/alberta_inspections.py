"""Preserve Alberta inspection rows, verify their program links and compare a frozen edition."""
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from directory_csv import directory_rows

FIELDS = ('Inspection_Date', 'Inspection_Reason', 'Non_Compliance', 'Enforcement_Action', 'Remedy_Date')
BASE = Path(__file__).resolve().parents[1] / 'data/alberta-dec-2025.json'
PRIOR = '2025-12-31'
PRIOR_URL = ('https://open.alberta.ca/dataset/e4ecb4fa-28b5-4abb-8c32-b2a76d2a6ee0/'
             'resource/96b84aa9-6d95-4156-ab1d-16a6025836b6/download/child-care-open-data-202512.csv')
CSV_DIGEST = '57acbd5af24bd2f4b65c5683f4c85371e55c09ca55092d1fe5fc8b0b5fe69da2'
INDEX_DIGEST = 'a5cfe2095f25acc8ca6da59bc622eee14aaead7fe68435c75450b47d19e805eb'


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def identity(name, address):
    # Use the ID as the only join key. Also require matching name and full address.
    return sha256(encode([' '.join(v.casefold().split()) for v in (name, address)])).hexdigest()


def build_index(data):
    if sha256(data).hexdigest() != CSV_DIGEST:
        raise ValueError('Review changed December 2025 Alberta CSV before updating the baseline')
    columns = {'Program ID', 'Program Name', 'Program Address', 'Program City', 'Postal Code', 'Capacity'}
    index = {}
    for row in directory_rows(data, columns, 'Alberta 2025'):
        key = row['Program ID'].strip().lower()
        if not re.fullmatch('[a-f0-9]{32}', key):
            raise ValueError('Invalid December 2025 program identifier')
        address = ', '.join(v for v in (row['Program Address'].strip(), row['Program City'].strip(),
                                       'AB', row['Postal Code'].strip()) if v)
        value = [identity(row['Program Name'], address), int(row['Capacity'])]
        # A single contradictory source row disqualifies this ID for comparisons.
        index[key] = value if index.get(key, value) == value else None
    if len(index) != 2913 or list(index.values()).count(None) != 3:
        raise ValueError('Alberta comparison inventory changed')
    return encode(index) + b'\n'


def load_index():
    raw = BASE.read_bytes()
    if sha256(raw).hexdigest() != INDEX_DIGEST:
        raise ValueError('Alberta comparison index changed')
    return json.loads(raw)


def earlier(row, index):
    match = index.get(row['id'][3:])
    if match and match[0] == identity(row['name'], row['address']):
        return match[1]
    return None


def day(value):
    if not value or value == '-':
        return ''
    if re.fullmatch(r'[0-9]{5}', value):
        return (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError('Unknown Alberta inspection date format')
    return date.fromisoformat(value).isoformat()


def inspection(row):
    fields = [row[k].strip() for k in FIELDS]
    fields = ['' if v.casefold() == 'null' else v for v in fields]
    fields[0], fields[4] = day(fields[0]), day(fields[4])
    return fields


def summary(records, period, index):
    start_year, start_month = divmod(period.year * 12 + period.month - 18, 12)
    start = date(start_year, start_month + 1, 1).isoformat()
    end = period.isoformat()
    if end <= PRIOR:
        raise ValueError('Alberta edition predates comparison')
    entries = []
    dates = findings = undated = matched = shared = changed = 0
    for row in records:
        key, history = row['id'], row['ab_history']
        if not re.fullmatch(r'ab-[a-f0-9]{32}', key) or not history or history != sorted(history, reverse=True):
            raise ValueError('Missing or unordered Alberta history')
        if row['ab_prior'] != earlier(row, index):
            raise ValueError('Alberta capacity comparison assigned to wrong program')
        shared += key[3:] in index
        if row['ab_prior'] is not None:
            matched += 1
            changed += row['capacity'] is not None and row['capacity'] != row['ab_prior']
        entries.append([key, row['name'], row['address'], row['capacity'], row['ab_prior'], history])
        seen = set()
        for when, reason, finding, action, remedy in history:
            if not when:
                if any((reason, finding, action, remedy)):
                    raise ValueError('Unattributed Alberta inspection details')
                undated += 1
                continue
            if not reason or day(when) != when or not start <= when <= end:
                raise ValueError('Invalid Alberta inspection date or reason')
            if remedy and (day(remedy) != remedy or remedy < when):
                raise ValueError('Invalid Alberta remedy date')
            if (action or remedy) and not finding:
                raise ValueError('Alberta action without a finding')
            seen.add(when)
            findings += bool(finding)
        dates += len(seen)
    return dict(start=start, end=end, baseline=PRIOR, baseline_url=PRIOR_URL, shared_ids=shared,
                comparable=matched, capacity_changes=changed, program_dates=dates, finding_rows=findings,
                undated_rows=undated, sha256=sha256(encode(sorted(entries))).hexdigest())


def attach(records, grouped, period):
    index = load_index()
    for row in records:
        row['ab_history'] = sorted(grouped[row['id'][3:]], reverse=True)
        row['ab_prior'] = earlier(row, index)
    return summary(records, period, index)


def validate(capture, previous=None):
    source = next((s for s in capture['sources'] if s['id'] == 'ab'), None)
    if not source:
        return
    rows = [r for r in capture['facilities'] if r['source'] == 'ab']
    info = summary(rows, date.fromisoformat(source['coverage_date']), load_index())
    if (info != source.get('inspections') or len(rows) != source['record_count']
            or sum(len(r['ab_history']) for r in rows) != source['source_rows']):
        raise ValueError('Alberta inspection capture does not reconcile')
    if info['comparable'] < 0.6 * len(rows) or info['program_dates'] < len(rows) or not info['finding_rows']:
        raise ValueError('Review Alberta inspection coverage or program ID turnover')
    old = next((s.get('inspections') for s in (previous or {}).get('sources', []) if s['id'] == 'ab'), None)
    if old and (info['end'] < old['end'] or any(info[k] <= 0.8 * old[k] for k in ('program_dates', 'finding_rows'))):
        raise ValueError('Review shrinking or older Alberta inspection release')


if __name__ == '__main__':
    from west_central import download
    data = Path(sys.argv[1]).read_bytes() if len(sys.argv) > 1 else download(PRIOR_URL)
    BASE.write_bytes(build_index(data))
    print(sha256(BASE.read_bytes()).hexdigest(), BASE.name)
