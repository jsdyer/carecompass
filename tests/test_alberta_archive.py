from collections import Counter
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import alberta_archive as archive


class AlbertaArchiveTests(unittest.TestCase):
    def test_relationships_and_totals(self):
        meta = json.loads((archive.OUTPUT/'manifest.json').read_text())
        config = json.loads(archive.CONFIG.read_text())
        self.assertEqual([(e['month'], e.get('sha256')) for e in meta['editions']],
                         [(k, v.get('sha256')) for k, v in config['editions'].items()])
        totals = [Counter() for _ in meta['editions']]
        ids = [set() for _ in totals]
        histories = {}
        for file in archive.OUTPUT.glob('dates-*.json'):
            for k, entries in json.loads(file.read_text()).items():
                self.assertEqual(file.stem, 'dates-' + k[:2])
                self.assertNotIn(k, histories)
                histories[k] = entries
        for era in (0, 1):
            listings = json.loads((archive.OUTPUT/f'list-{era}.json').read_text())
            for key, ident, name, city, isolated, mixed, snapshots in listings:
                if isolated:
                    self.assertEqual(len(snapshots), 1)
                if mixed:
                    self.assertNotIn(key, histories)
                observed = {i: Counter() for i, *_ in snapshots}
                days = set()
                for day, versions in histories.pop(key, []):
                    self.assertNotIn(day, days)
                    days.add(day)
                    seen = set()
                    for editions, rows in versions:
                        for i in editions:
                            self.assertNotIn(i, seen)
                            seen.add(i)
                            start, end = archive.window(meta['editions'][i]['month'])
                            self.assertTrue(start <= day[:7] <= end)
                            observed[i].update(dates=1, rows=sum(row[-1] for row in rows),
                                               marked=any(row[1] for row in rows))
                for i, kind, capacity, count, marked, blanks, total, conflict in snapshots:
                    self.assertEqual(meta['editions'][i]['month'] >= '2021', bool(era))
                    self.assertNotIn(ident, ids[i])
                    ids[i].add(ident)
                    if conflict:
                        self.assertIsNone(capacity)
                    if not mixed:
                        self.assertEqual(observed[i], Counter(dates=count, marked=marked, rows=total-blanks))
                    totals[i].update(programs=1, rows=total, dated=count, undated=blanks, findings=marked,
                                     contested=conflict, mixed=mixed, withheldRows=total if mixed else 0)
        self.assertFalse(histories)
        for i, s in enumerate(meta['editions']):
            if s.get('gap'):
                self.assertFalse(totals[i])
            else:
                self.assertTrue(totals[i])
                for k, n in totals[i].items():
                    self.assertEqual(n, s[k], (s['month'], k))
        self.assertEqual(sum(c['rows'] for c in totals), 604081)
        self.assertEqual(sum(bool(c) for c in totals), 42)

    def test_aggregate_overlap_skips_gaps_and_identity_conflicts(self):
        meta = json.loads((archive.OUTPUT/'manifest.json').read_text())
        editions = meta['editions']
        self.assertEqual(sum('overlap' in e for e in editions), 38)
        # Independently reconstruct all intersections from published date
        # versions. Different remedy dates alone do not imply new findings.
        by_key = {}
        for era in range(2):
            for key, _, _, _, isolated, _, snapshots in json.loads((archive.OUTPUT/f'list-{era}.json').read_text()):
                if not isolated:
                    by_key[key] = {s[0] for s in snapshots}
        shared, changed = Counter(), Counter()
        for file in archive.OUTPUT.glob('dates-*.json'):
            for key, entries in json.loads(file.read_text()).items():
                if key not in by_key:
                    continue
                for day, versions in entries:
                    observations = {i: sorted(code for _,code,*_,count in rows if code for n in range(count))
                                    for indices, rows in versions for i in indices}
                    for i in observations.keys() & {a+1 for a in observations}:
                        shared[i] += 1
                        changed[i] += int(observations[i] != observations[i-1])
        for i, ed in enumerate(editions):
            if i == 0 or ed.get('gap') or editions[i-1].get('gap') or ed['month']=='2021-03':
                self.assertNotIn('overlap', ed)
                continue
            pair = ed['overlap']
            self.assertEqual((pair['shared'], pair['revised']), (shared[i], changed[i]))
            self.assertEqual(sum(pair[k] for k in ['after','shared','excluded','unmatched']), ed['dated'])

    def test_swapped_fields_and_review_dates(self):
        def parse(month, fields):
            raw = ('ID,Type,Name,Street,City,Postal,Phone,Capacity,Inspection Date,Reason,X,Y,Action,Date\r\n'
                   + 'a'*32+',DAY CARE,Example,Main,Town,AB,,10,8/12/2020,VISIT,'+fields+',ORDER,8/22/2020\r\n')
            return next(archive.parse(raw.encode(), month))[-1]
        self.assertEqual(parse('2020-09', 'SCHEDULE 1,section 4'),
                         ('VISIT', 'section 4', 'SCHEDULE 1', 'ORDER', '2020-08-22', ''))
        self.assertEqual(parse('2020-12', 'section 4,SCHEDULE 1'),
                         ('VISIT', 'section 4', 'SCHEDULE 1', 'ORDER', '', '2020-08-22'))
        with self.assertRaises(ValueError):
            parse('2020-06', 'section 4,SCHEDULE 1')

    def test_no_ambiguous_cross_period_or_renamed_links(self):
        first = archive.key_for(0, 'abcd', archive.identity('Centre', 'Street'))
        for era, name, street in [(1, 'Centre', 'Street'), (0, 'Centre', 'Avenue'), (0, 'Park', 'Street')]:
            self.assertNotEqual(first, archive.key_for(era, 'abcd', archive.identity(name, street)))
        self.assertEqual(first, archive.key_for(0, 'abcd', archive.identity(' CENTRE ', 'street')))
