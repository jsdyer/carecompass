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

    def test_failed_transit_download_keeps_previous_check_and_stop_points(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'stops.json'
            path.write_text(json.dumps(self.doc))
            before = path.read_bytes()
            with patch.object(stops, 'fetch', side_effect=OSError('network')):
                self.assertFalse(stops.refresh(path))
            self.assertEqual(path.read_bytes(), before)
