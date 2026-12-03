"""Check the published Yukon directory against retained rows, without changing a licence-check date."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from territories import download, yukon

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / 'data/yukon-directory-check.json'


def digest(rows):
    ordered = sorted(rows, key=lambda row: row['id'])
    return hashlib.sha256(json.dumps(ordered, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode()).hexdigest()


def confirm(source, rows):
    expected = digest(rows)
    for _ in range(2):
        current, details = yukon(download(source['endpoint']).decode(), source)
        if len(current) < source['minimum_records'] or digest(current) != expected:
            return None
    return {'endpoint': source['endpoint'], 'sha256': expected, 'count': len(rows),
            'source_updated': details['source_updated'], 'checked_at': datetime.now(timezone.utc).isoformat()}


def applies(receipt, source, rows):
    return (receipt.get('endpoint') == source['endpoint'] and receipt.get('count') == len(rows)
            and receipt.get('sha256') == digest(rows))


if __name__ == '__main__':
    settings = json.loads((ROOT / 'web/config.json').read_text())
    source = next(s for s in settings['sources'] if s['id'] == 'yt')
    capture = json.loads((ROOT / 'web/data/latest.json').read_text())
    rows = [row for row in capture['facilities'] if row['source'] == 'yt']
    receipt = confirm(source, rows)
    if receipt is None:
        raise SystemExit('Published Yukon rows differ. Run the full source and permission check to import changes.')
    RECEIPT.write_text(json.dumps(receipt, indent=2) + '\n')
    print('Confirmed', receipt['count'], 'unchanged Yukon directory records at', receipt['checked_at'])
