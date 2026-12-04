"""Record a complete independent check of unchanged territorial listings."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from check_yukon_directory import digest
from territories import collect_source

ROOT = Path(__file__).resolve().parents[1]
CHECKS = ROOT / 'data' / 'territory-checks'


def evidence(source, rows):
    # Bind the verification to the exact records, edition and reuse basis.
    keys = ('id', 'endpoint', 'licence_url', 'attribution', 'source_updated', 'coverage_date', 'documents')
    meta = {key: source.get(key) for key in keys}
    return dict(endpoint=source['endpoint'], count=len(rows), rows_sha256=digest(rows),
                edition_sha256=sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest())


def matching_check(source, rows):
    path = CHECKS / (source['id'] + '.json')
    if source['id'] not in ('yt', 'nu', 'nt') or not path.exists():
        return None
    receipt = json.loads(path.read_text())
    if receipt.get('evidence') == evidence(source, rows):
        return receipt
    return None


def check(code):
    config = json.loads((ROOT / 'web/config.json').read_text())
    source = next(s for s in config['sources'] if s['id'] == code)
    saved = json.loads((ROOT / 'web/data/latest.json').read_text())
    previous = next(s for s in saved['sources'] if s['id'] == code)
    rows = [row for row in saved['facilities'] if row['source'] == code]
    current, detail = collect_source(source)
    proof = evidence(detail, current)
    if proof != evidence(previous, rows):
        raise SystemExit('Directory or edition changed. Review a full refresh before publication.')
    receipt = dict(method='direct', checked_at=datetime.now(timezone.utc).isoformat(), evidence=proof)
    CHECKS.mkdir(exist_ok=True)
    path = CHECKS / (code + '.json')
    path.write_text(json.dumps(receipt, indent=2) + '\n')
    print('Verified permissions and', len(rows), 'unchanged records. Review', path)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', choices=['yt', 'nu', 'nt'])
    check(parser.parse_args().source)
