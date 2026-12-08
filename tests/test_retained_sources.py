import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from refresh import collect, capture, write_capture, seed_new_territories
from territories import PermissionPageUnavailable, SourceUnavailable
from check_yukon_directory import applies, confirm, digest
from communities import build_guides


class RetainedSourceTests(unittest.TestCase):
    def setUp(self):
        self.source = {'id': 'yt', 'endpoint': 'https://yukon.ca/en/find-child-care',
                       'licence_url': 'https://yukon.ca/en/copyright', 'minimum_records': 1}
        self.row = {'id': 'yt-one', 'source': 'yt', 'province': 'YT', 'name': 'Example'}
        self.stamp = '2026-01-01T00:00:00+00:00'
        self.previous = {'checked_at': self.stamp, 'facilities': [self.row],
                         'sources': [{**self.source, 'record_count': 1}]}

    def test_network_failure_preserves_rows_and_check_date_and_reports_failed_check(self):
        with patch('refresh.collect_one', side_effect=SourceUnavailable('HTTP 403')):
            result = collect({'sources': [self.source]}, self.previous)
        self.assertEqual(result['facilities'], [self.row])
        self.assertEqual(result['checked_at'], self.stamp)
        self.assertEqual(result['retained_sources'], ['yt'])
        self.assertEqual(result['sources'][0]['check_error'], 'HTTP 403')
        self.assertGreater(result['last_attempt_at'], result['checked_at'])
        with tempfile.TemporaryDirectory() as tmp, patch('refresh.ROOT', Path(tmp)):
            (Path(tmp)/'web').mkdir()
            write_capture(result)
            status = json.loads((Path(tmp)/'web/data/status.json').read_text())
            self.assertEqual(status['checked_at'], self.stamp)  # Existing watchdog remains truthful.
            self.assertEqual(status['sources'][0]['check_status'], 'retained')

    def test_yukon_directory_match_does_not_advance_permission_check_or_release_changes(self):
        source = {**self.source, 'minimum_records': 1}
        proof = {'endpoint': source['endpoint'], 'sha256': digest([self.row]), 'count': 1,
                 'checked_at': '2026-01-02T00:00:00+00:00'}
        self.assertTrue(applies(proof, source, [self.row]))
        changed = {**self.row, 'name': 'Changed'}
        self.assertFalse(applies(proof, source, [changed]))
        with patch('check_yukon_directory.download', return_value=b'directory') as fetch, patch(
            'check_yukon_directory.yukon', side_effect=[([self.row], {'source_updated':'2025-01-01'}),
                                                       ([changed], {'source_updated':'2025-01-02'})]):
            self.assertIsNone(confirm(source, [self.row]))
            self.assertEqual(fetch.call_count, 2)
        with tempfile.TemporaryDirectory() as tmp:
            receipt = Path(tmp) / 'check.json'
            receipt.write_text(json.dumps(proof))
            with patch('refresh.collect_one', side_effect=PermissionPageUnavailable('HTTP 403')), patch(
                'check_yukon_directory.RECEIPT', receipt), patch('check_yukon_directory.confirm', return_value=None):
                result = collect({'sources': [source]}, self.previous)
        detail = result['sources'][0]
        self.assertEqual(result['facilities'], [self.row])
        self.assertEqual((detail['checked_at'], detail['check_status']), (self.stamp, 'retained'))
        self.assertEqual((detail['directory_checked_at'], detail['directory_check_result']),
                         (proof['checked_at'], 'differs'))

    def test_independent_checks_require_matching_records_and_preserve_the_failed_attempt(self):
        from check_territory import evidence
        later = '2026-02-01T00:00:00Z'
        proof = evidence(self.source, [self.row])
        with tempfile.TemporaryDirectory() as tmp, patch('check_territory.CHECKS', Path(tmp)), patch(
                'refresh.collect_one', side_effect=SourceUnavailable('HTTP 403')):
            path = Path(tmp) / 'yt.json'
            def result():
                return collect({'sources':[self.source]}, self.previous)['sources'][0]
            path.write_text(json.dumps(dict(method='indexed_review', reviewed_at=later, evidence=proof)))
            detail = result()
            self.assertEqual((detail['checked_at'], detail['indexed_review_at']), (self.stamp, later))
            path.write_text(json.dumps(dict(method='direct', checked_at=later, evidence=proof)))
            detail = result()
            self.assertEqual((detail['checked_at'], detail['independent_checked_at']), (later, later))
            self.assertEqual((detail['check_status'], detail['check_error']), ('retained', 'HTTP 403'))
            review = '2026-02-02T00:00:00Z'
            path.write_text(json.dumps(dict(method='direct',checked_at=later,evidence=proof,indexed_review=dict(reviewed_at=review))))
            self.assertEqual((result()['checked_at'],result()['indexed_review_at']), (later,review))
            self.row['name'] = 'Changed'
            self.assertNotIn('indexed_review_at',result())
            self.assertEqual(result()['checked_at'], self.stamp)
            self.row['name'] = 'Example'
            self.previous['sources'][0]['source_updated'] = '2026-02-02'
            self.assertEqual(result()['checked_at'], self.stamp)

    def test_invalid_schema_or_changed_reuse_terms_cannot_fall_back(self):
        with patch('refresh.collect_one', side_effect=ValueError('permission changed')), self.assertRaises(ValueError):
            collect({'sources': [self.source]}, self.previous)

    def test_no_capture_changed_endpoint_or_incomplete_saved_data_fails(self):
        cases = [None, {**self.previous, 'facilities': []},
                 {**self.previous, 'sources': [{**self.previous['sources'][0], 'endpoint': 'https://example.ca/new'}]}]
        for previous in cases:
            with self.subTest(previous=previous), patch('refresh.collect_one', side_effect=SourceUnavailable('HTTP 403')), self.assertRaises((SourceUnavailable, ValueError)):
                collect({'sources': [self.source]}, previous)

    def test_recovered_source_removes_warning_and_other_source_dates_do_not_advance(self):
        other = {**self.source, 'id': 'nu'}
        self.previous['sources'].append({**other, 'record_count': 1, 'checked_at': self.stamp})
        self.previous['facilities'].append({**self.row, 'id': 'nu-one', 'source': 'nu', 'province': 'NU'})
        self.previous['sources'][0].update(check_status='retained', check_error='timeout')
        with patch('refresh.collect_one', return_value=([self.row], {**self.source, 'record_count': 1})) as fetch:
            result = collect({'sources': [self.source, other]}, self.previous, only='yt')
        fetch.assert_called_once_with(self.source)
        self.assertEqual(result['checked_at'], self.stamp)
        self.assertEqual(result['retained_sources'], [])
        self.assertNotIn('check_error', result['sources'][0])
        self.assertEqual(result['sources'][1]['checked_at'], self.stamp)
        self.assertGreater(result['sources'][0]['checked_at'], self.stamp)

    def test_initial_capture_never_replaces_a_newer_verified_source(self):
        config = json.loads((Path(__file__).resolve().parents[1]/'web/config.json').read_text())
        result = seed_new_territories(self.previous, config)
        self.assertEqual([r for r in result['facilities'] if r['source']=='yt'], [self.row])
        self.assertEqual({s['id'] for s in result['sources']}, {'yt','nt','nu'})
        self.assertEqual(len([r for r in result['facilities'] if r['source']=='nt']), 127)
