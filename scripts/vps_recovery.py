"""Recheck the two reviewed territorial sources without sending any listing data."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from check_territory import evidence as fingerprint
from territories import collect_source, SourceUnavailable

ROOT = Path(__file__).resolve().parents[1]
CODES = ('yt', 'nu')


def configured():
    data = json.loads((ROOT/'web/config.json').read_text())
    return {s['id']: s for s in data['sources'] if s['id'] in CODES}


def proof(source, rows):
    result = fingerprint(source, rows)
    # The receiver supplies the pinned endpoint. Do not transmit contact data,
    # URLs, exception details or any timestamps from the downloaded material.
    return {k: result[k] for k in ('count', 'rows_sha256', 'edition_sha256')}


def collect():
    sources = configured()
    result = {}
    last_error = None
    for code in CODES:
        try:
            # The normal adapter checks reproduction terms and repeated source
            # inventories. Nunavut also verifies all four reviewed PDF hashes.
            rows, detail = collect_source(sources[code])
        except (SourceUnavailable, OSError, ValueError) as error:
            last_error = error
            print('Unable to confirm', code, type(error).__name__)
            continue
        result[code] = proof(detail, rows)
    if not result:
        # Expose the final failure to the local classifier only.
        raise ValueError('No complete territorial checks') from last_error
    return result


def apply(evidence, checked_at):
    """Accept independent proof only for the exact saved providers and edition."""
    import refresh  # Only the repository receiver needs the complete app.
    if not isinstance(evidence, dict) or not evidence or set(evidence) - set(CODES):
        raise ValueError('Unexpected territorial evidence')
    now = datetime.now(timezone.utc)
    if not isinstance(checked_at, str):
        raise ValueError('Invalid check time')
    at = datetime.strptime(checked_at, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    if at.strftime('%Y-%m-%dT%H:%M:%SZ') != checked_at or not now - timedelta(minutes=90) <= at <= now:
        raise ValueError('Territorial check outside the receipt window')
    saved = json.loads((ROOT/'web/data/latest.json').read_text())
    sources = configured()
    accepted = {}
    for code, incoming in evidence.items():
        source, = (s for s in saved['sources'] if s['id'] == code)
        rows = [r for r in saved['facilities'] if r['source'] == code]
        refresh.validate_records(rows, sources[code])
        expected = fingerprint(source, rows)
        target = ROOT/'data/territory-checks'/f'{code}.json'
        previous = json.loads(target.read_text()) if target.exists() else {}
        previous_times = [source['checked_at']]
        if source.get('independent_checked_at'):
            previous_times.append(source['independent_checked_at'])
        if previous.get('method') == 'direct':
            previous_times.append(previous['checked_at'])
        if (not isinstance(incoming, dict) or type(incoming.get('count')) is not int
                or incoming != proof(source, rows) or len(rows) != source['record_count']
                or any(source.get(k) != sources[code].get(k) for k in ('endpoint','licence_url'))
                or at <= max(map(refresh.checked_time, previous_times))):
            print('Skipped unchanged, older or mismatched evidence for', code)
            continue
        accepted[target] = dict(method='direct', checked_at=checked_at, evidence=expected)
        # Keep the GitHub attempt, retention notice and failure reason separate.
        source.update(checked_at=checked_at, independent_checked_at=checked_at)
        for key in ('directory_checked_at', 'indexed_review_at'):
            source.pop(key, None)
    if not accepted:
        raise ValueError('No newer proof matching the current territorial editions')
    if saved['record_count'] != len(saved['facilities']):
        raise ValueError('Saved directory count mismatch')
    saved['checked_at'] = min((s['checked_at'] for s in saved['sources']), key=refresh.checked_time)
    refresh.write_capture(saved, root=ROOT)
    for target, receipt in accepted.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(receipt, indent=2) + '\n')
        print('Confirmed the saved territorial edition for', target.stem)
