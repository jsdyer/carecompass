"""Column storage for the browser copy. Leave all source rows and exports intact."""
import gzip
import hashlib
from itertools import groupby
import json


def column(values):
    # Replace repeated text with first-seen indices. Never coerce other types.
    if values and all(isinstance(v, str) for v in values):
        codes = {v: i for i, v in enumerate(dict.fromkeys(values))}
        if len(codes) * 2 < len(values):
            return [list(codes), [codes[v] for v in values]]
    return [None, values]


def table(rows):
    # Keep field order, including optional fields that vary by record.
    groups = []
    for fields, run in groupby(rows, lambda row: tuple(row) if isinstance(row, dict) else len(row)):
        records = list(run)
        keys = None if isinstance(fields, int) else fields
        columns = [column([r[k] for r in records]) for k in (range(fields) if keys is None else keys)]
        groups.append([keys, len(records), columns])
    return groups


def pack(data):
    data['facilities'] = table(data['facilities'])
    return data


def publish(stage):
    """Write deterministic copies and tell this build which ones to use."""
    copies = {}
    for path in [stage / 'data/latest.json']:
        if not path.is_file() or path.stat().st_size < 50_000:
            continue
        raw = path.read_bytes()
        try:
            doc = pack(json.loads(raw))
            plain = json.dumps(doc, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
            packed = gzip.compress(plain.encode(), compresslevel=9, mtime=0)
        except (ValueError, KeyError, TypeError) as error:
            print(f'::warning::Keeping standard JSON for {path.name} ({type(error).__name__})')
            continue
        normal = len(gzip.compress(raw, compresslevel=6, mtime=0))
        # Prefer the original file when the reduction is negligible.
        if len(packed) >= normal * 0.95:
            print(f'{path.name}: standard gzip preferred ({normal:,} bytes)')
            continue
        digest = hashlib.sha256(packed).hexdigest()[:16]
        copy = path.with_name(f'{path.stem}.{digest}.compact.gz')
        copy.write_bytes(packed)
        copies[path.relative_to(stage).as_posix()] = copy.relative_to(stage).as_posix()
        print(f'{path.name}: {len(raw):,} bytes, {normal:,} gzip, {len(packed):,} compact')
        if len(packed) > 1_600_000:
            print(f'::warning::{path.name} exceeds the {1_600_000:,}-byte browser download budget')
    reader = stage / 'compact.mjs'
    marker = '/* browser copies */ {}'
    source = reader.read_text(encoding='utf-8')
    if source.count(marker) != 1:
        raise ValueError('Missing browser copy marker')
    reader.write_text(source.replace(marker, json.dumps(copies, sort_keys=True)), encoding='utf-8')
