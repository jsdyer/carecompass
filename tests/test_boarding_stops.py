from datetime import datetime
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import boarding_stops as stops


class BoardingStopTest(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(stops.TARGET.read_text())

    def test_every_published_id_and_stop_code_is_unique_and_points_are_hashed(self):
        stops.validate(self.doc)
        self.doc['stops'][0][3] += 1
        with self.assertRaises(ValueError):
            stops.validate(self.doc)
        self.doc['stops'][0][1] = self.doc['stops'][1][1]
        self.doc['digest'] = stops.digest(self.doc)
        with self.assertRaises(ValueError):
            stops.validate(self.doc)

    def test_join_checks_source_digest_code_name_and_pickup_location(self):
        stream = io.BytesIO()
        with ZipFile(stream, 'w') as archive:
            archive.writestr('feed_info.txt', 'feed_version,feed_start_date,feed_end_date\n'
                             + self.doc['version'] + ',20200101,20991231\n')
            archive.writestr('stops.txt', 'stop_id,stop_code,stop_name,location_type,stop_lat,stop_lon\n'
                             '7,50120,"Test, Bay 1",0,49.1,-122.68\n')
        raw = stream.getvalue()
        board = dict(self.doc, timezone='Etc/GMT+7', days=['2026-12-17'], routes={'R1': {}},
                     sha256=stops.sha256(raw).hexdigest(), stops={'7': ['50120', 'Test, Bay 1', ['R1']]})
        now = datetime.fromisoformat('2026-12-17T15:00:00+00:00')
        with patch.object(stops, 'validate'):  # allow a single synthetic stop
            self.assertEqual(stops.compile_index(board, raw, now)['stops'],
                             [['7','50120','Test, Bay 1',49100000,-122680000]])
            for change in ({'sha256': 'wrong'}, {'version': 'mismatch'}, {'days': ['2025-10-01']}, {'routes': {}},
                           {'stops': {'7': ['50121', 'Test, Bay 1', ['R1']]}},
                           {'stops': {'7': ['50120', 'Elsewhere', ['R1']]}}):
                with self.assertRaises(ValueError):
                    stops.compile_index(dict(board, **change), raw, now)

    def test_merged_signup_without_feed_info_requires_matching_hash_and_service_each_day(self):
        now = datetime.fromisoformat('2027-01-03T15:00:00+00:00')
        def archive(extra):
            stream = io.BytesIO()
            with ZipFile(stream, 'w') as z:
                z.writestr('calendar.txt', 'service_id,start_date,end_date,monday,tuesday,wednesday,thursday,friday,saturday,sunday\n'
                           'a,20261201,20270103,0,0,0,0,0,0,1\n')
                z.writestr('calendar_dates.txt', 'service_id,date,exception_type\n' + extra)
                z.writestr('stops.txt', 'stop_id,stop_code,stop_name,location_type,stop_lat,stop_lon\n'
                           '7,50120,Bay,0,49.1,-122.68\n')
            return stream.getvalue()
        raw = archive('b,20270104,1\n')
        board = dict(self.doc, version='unversioned', timezone='America/Vancouver',
                     days=['2027-01-03','2027-01-04'], routes={'R1': {}},
                     sha256=stops.sha256(raw).hexdigest(), stops={'7': ['50120', 'Bay', ['R1']]})
        with patch.object(stops, 'validate'):
            result = stops.compile_index(board, raw, now)
            self.assertEqual(result['through'], '2027-01-04')
            self.assertEqual(result['sha256'], board['sha256'])
            for change in ({'version':'guessed'}, {'sha256':'0'*64}, {'days':['2027-01-03','2027-01-05']}):
                with self.assertRaises(ValueError):
                    stops.compile_index(dict(board, **change), raw, now)
            for extra in ('', 'b,20270104,1\na,20270103,2\n', 'b,20270104,1\nb,20270104,2\n'):
                changed = archive(extra)
                with self.assertRaises(ValueError):
                    stops.compile_index(dict(board, sha256=stops.sha256(changed).hexdigest()), changed, now)

    def test_failed_transit_download_keeps_previous_check_and_stop_points(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'stops.json'
            path.write_text(json.dumps(self.doc))
            before = path.read_bytes()
            with patch.object(stops, 'fetch', side_effect=OSError('network')):
                self.assertFalse(stops.refresh(path))
            self.assertEqual(path.read_bytes(), before)
