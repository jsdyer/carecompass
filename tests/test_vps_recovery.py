"""The VPS can confirm an exact source without publishing a new contact list."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import check_territory
from refresh import retained_source
import vps_recovery as vps


class TerritorialProofs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        location = patch.object(vps, 'ROOT', self.root)
        location.start()
        self.addCleanup(location.stop)
        self.path = self.root/'web/data/latest.json'
        self.path.parent.mkdir(parents=True)
        self.old = '2020-01-01T12:00:00Z'
        self.stamp = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        config = json.loads((ROOT/'web/config.json').read_text())
        self.sources = [dict(s,minimum_records=1) for s in config['sources'] if s['id'] in vps.CODES]
        (self.root/'web/config.json').write_text(json.dumps(dict(sources=self.sources)))
        rows = [dict(id=k+'-a',source=k,name='Example',phone='Private example') for k in vps.CODES]
        self.saved = dict(schema=1,record_count=len(rows),last_attempt_at=self.old,checked_at=self.old,
                          retained_sources=list(vps.CODES),facilities=rows,sources=[
                              dict(s,checked_at=self.old,record_count=1,check_status='retained',
                                   check_failed_at='permission_page') for s in self.sources])
        self.path.write_text(json.dumps(self.saved))
        self.proofs = {s['id']:vps.proof(s,[r for r in rows if r['source']==s['id']]) for s in self.sources}

    def test_partial_collection_omits_errors_contacts_and_dates(self):
        def collect(source):
            if source['id']=='nu':
                raise vps.SourceUnavailable('private diagnostic')
            return [self.saved['facilities'][0]],source
        with patch.object(vps,'collect_source',side_effect=collect):
            result = vps.collect()
        self.assertEqual(result,{'yt':self.proofs['yt']})
        self.assertEqual(set(result['yt']),{'count','edition_sha256','rows_sha256'})
        self.assertNotIn('private',json.dumps(result).lower())
        with patch.object(vps,'collect_source',side_effect=ValueError('permission changed')):
            with self.assertRaises(ValueError):vps.collect()

    def test_no_evidence_keeps_the_last_failure_for_local_diagnostics(self):
        failure = vps.SourceUnavailable('private upstream detail')
        with patch.object(vps, 'collect_source', side_effect=[ValueError('changed'), failure]), \
                self.assertRaisesRegex(ValueError, '^No complete territorial checks$') as context:
            vps.collect()
        self.assertIs(context.exception.__cause__, failure)

    def test_exact_evidence_survives_later_automatic_failure(self):
        vps.apply({'yt':self.proofs['yt'],'nu':dict(self.proofs['nu'],count=2)},self.stamp)
        data=json.loads(self.path.read_text())
        self.assertEqual(self.saved['facilities'],data['facilities'])
        self.assertEqual(self.old,data['checked_at'])
        sources={s['id']:s for s in json.loads((self.path.parent/'status.json').read_text())['sources']}
        self.assertEqual(sources['yt']['independent_checked_at'],self.stamp)
        self.assertEqual(sources['nu']['checked_at'],self.old)
        self.assertEqual(sources['yt']['check_failed_at'],'permission_page')
        with patch('builtins.print'), patch.object(check_territory,'CHECKS',self.root/'data/territory-checks'):
            source=next(s for s in self.sources if s['id']=='yt')
            _,details=retained_source(source,self.saved,ValueError('test'),self.stamp)
            self.assertEqual(details['checked_at'],self.stamp)
        with self.assertRaises(ValueError):vps.apply({'yt':self.proofs['yt']},self.stamp)
        vps.apply({'nu':self.proofs['nu']},self.stamp)
        status=json.loads((self.path.parent/'status.json').read_text())
        self.assertEqual(status['automated_checked_at'],self.stamp)

    def test_changed_rows_edition_count_wrong_scope_and_dates_rejected(self):
        before=self.path.read_bytes()
        yt=self.proofs['yt']
        for receipt in ({},{'mb':yt},{'yt':dict(yt,rows_sha256='a'*64)},
                        {'yt':dict(yt,count=True)},{'yt':dict(yt,edition_sha256='a'*64)},
                        {'yt':dict(yt,phone='unexpected')}):
            with self.assertRaises(ValueError):vps.apply(receipt,self.stamp)
        for at in [self.old,(datetime.now(timezone.utc)+timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')]:
            with self.assertRaises(ValueError):vps.apply(self.proofs,at)
        self.assertEqual(before,self.path.read_bytes())

class DispatchTests(unittest.TestCase):
    def test_dispatch_is_bound_to_repository_bot_branch_attempt_and_window(self):
        import base64
        import gzip
        import vps_receipt

        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'event.json'
            env = dict(GITHUB_REPOSITORY='jsdyer/carecompass', GITHUB_EVENT_NAME='workflow_dispatch',
                       GITHUB_REF='refs/heads/main', GITHUB_RUN_ATTEMPT='1', GITHUB_ACTOR=vps_receipt.ACTOR,
                       GITHUB_TRIGGERING_ACTOR=vps_receipt.ACTOR, GITHUB_EVENT_PATH=str(path))
            for age in (0, 91, -1):
                stamp = (now - timedelta(minutes=age)).strftime('%Y-%m-%dT%H:%M:%SZ')
                record = dict(v=1,repo=env['GITHUB_REPOSITORY'],checked_at=stamp,evidence={'test':1})
                payload = base64.b64encode(gzip.compress(json.dumps(record).encode())).decode()
                path.write_text(json.dumps({'inputs':{'receipt':payload}}))
                if age == 0:
                    self.assertEqual(vps_receipt.receive(env,now), (record['evidence'],stamp))
                else:
                    with self.assertRaises(ValueError):vps_receipt.receive(env,now)
                for key,bad in [('GITHUB_REPOSITORY','jsdyer/other'), ('GITHUB_REF','refs/heads/feature'),
                                ('GITHUB_ACTOR','unknown'), ('GITHUB_TRIGGERING_ACTOR','unknown'),
                                ('GITHUB_RUN_ATTEMPT','2'), ('GITHUB_EVENT_NAME','push')]:
                    with self.assertRaises(ValueError):vps_receipt.receive({**env,key:bad},now)
