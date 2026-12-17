"""Validate a directory against its own previous release before publication."""
from collections import Counter
from datetime import datetime


def check_inventory(rows, detail, previous):
    source = detail['id']
    label = source.upper()
    if detail.get('record_count') != len(rows):
        raise ValueError(f'{label} inventory count does not match output')
    if not previous:
        return
    old = next((s for s in previous['sources'] if s['id'] == source), None)
    if old is None:
        return
    prior = [r for r in previous['facilities'] if r['source'] == source]
    before = {r['id']: r for r in prior}
    after = {r['id']: r for r in rows}
    if len(before) != len(prior) or old['record_count'] != len(prior):
        raise ValueError(f'{label} previous inventory invalid')
    lost = before.keys() - after.keys()
    new = after.keys() - before.keys()
    common = before.keys() & after.keys()
    changes = sum(before[k] != after[k] for k in common)
    print(f'{label} {detail.get("check_status", "saved")}: {len(before)} → {len(after)} listings, '
          f'{len(common)} shared IDs, {changes} changed, {len(new)} new IDs, {len(lost)} absent IDs',
          flush=True)

    # These releases have dates supplied by their publishers, independent of
    # when our collector happened to run. Only compare like-for-like fields.
    fields = {
        'ab': ('coverage_date', 'source_updated'), 'on': ('coverage_date', 'source_updated'),
        'ns': ('source_updated',), 'nb': ('source_updated',), 'qc': ('source_updated',),
    }.get(source, ())
    if fields and old.get('endpoint') == detail.get('endpoint'):
        for field in fields:
            last, current = old.get(field), detail.get(field)
            if last and (not current or datetime.fromisoformat(current) < datetime.fromisoformat(last)):
                raise ValueError(f'{label} publication date moved backwards or disappeared: {field}')
            if current != last:
                break  # A newer coverage period may have an earlier file modification time.
        else:
            if (source != 'qc' and detail.get('source_updated') and (lost or new)):
                raise ValueError(f'{label} listing IDs changed within the same published edition')
        # NB contact details come from a second independently dated table.
        if source == 'nb' and old.get('sites_source_updated'):
            current = detail.get('sites_source_updated')
            if not current or datetime.fromisoformat(current) < datetime.fromisoformat(old['sites_source_updated']):
                raise ValueError('NB contact publication date moved backwards or disappeared')

    if source in ('bc', 'ab', 'on', 'ns', 'nb', 'nl') and changes:
        check_reassigned_contacts(label, before, after, common)
    return lost


def check_reassigned_contacts(label, before, after, common):
    # A provider can move, change name, or share a building with other
    # programs. Only flag a unique matching contact that has migrated from
    # another *still present* identifier. Never join or rewrite rows by name.
    def contact(row):
        parts = tuple((row.get(k) or '').strip().casefold() for k in ('name', 'city', 'address'))
        return parts if all(parts) else None
    counts = Counter(map(contact, before.values()))
    current = Counter(map(contact, after.values()))
    owner = {contact(before[k]): k for k in common}
    for key in common:
        identity = contact(after[key])
        if (identity and counts[identity] == current[identity] == 1 and identity in owner
                and owner[identity] != key):
            raise ValueError(f'{label} provider and address moved between existing IDs. Review before publishing')
