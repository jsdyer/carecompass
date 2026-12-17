"""A changed website must not replace the last complete, identifiable directory."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from refresh import collect, write_capture
from territories import (NT_LEGACY, NT_DIRECTORY, NT_TERMS, NWTDirectoryMoved,
                         SourceUnavailable, nt_table_page, collect_source, PERMISSIONS)

MOVED = f"""<link rel="canonical" href="{NT_DIRECTORY}">
<h1>Licensed early learning and childcare programs directory</h1>
<div class="views-row"><h2><a href="/childcare-establishment/example">Example</a></h2></div>"""


class MovedDirectory(unittest.TestCase):
    def test_specific_successor_on_any_page_only(self):
        for page in (0, 1, 6):
            with self.assertRaises(NWTDirectoryMoved):
                nt_table_page(MOVED, NT_LEGACY, page)
        for bad in ('', MOVED.replace('gnwt.ca','unknown.example'),
                    MOVED.replace('views-row','unknown'), MOVED.replace('<h1>','<h3>'),
                    MOVED + '<table class="views-table"></table>'):
            with self.assertRaises(ValueError):
                nt_table_page(bad, NT_LEGACY, 0)
        with self.assertRaises(ValueError):
            nt_table_page(MOVED, 'https://example.com', 0)

    def test_terms_fallback_is_limited_to_transport_failures(self):
        source = dict(id='nt', endpoint=NT_LEGACY, licence_url='https://www.gov.nt.ca/terms', attribution='GNWT')
        with patch('territories.download', side_effect=[SourceUnavailable('504'),PERMISSIONS['nt'].encode(),MOVED.encode()]) as fetch:
            with self.assertRaises(NWTDirectoryMoved):
                collect_source(source)
            self.assertEqual([c.args[0] for c in fetch.call_args_list],[source['licence_url'],NT_TERMS,NT_LEGACY])
        with patch('territories.download', return_value=b'changed conditions') as fetch:
            with self.assertRaises(ValueError):
                collect_source(source)
            self.assertEqual(fetch.call_count,1)

    def test_retains_records_without_redating_and_reports_to_status(self):
        source = dict(id='nt', endpoint=NT_LEGACY, licence_url='https://www.gov.nt.ca/terms',minimum_records=1)
        row = dict(id='nt-1', source='nt', province='NT', name='Test site',official_url=NT_LEGACY+'/example')
        stamp='2026-12-16T08:00:00+00:00'
        previous=dict(checked_at=stamp,facilities=[row],sources=[dict(source,record_count=1)])
        config=dict(sources=[source])
        with patch('refresh.collect_one',side_effect=NWTDirectoryMoved('Directory moved')):
            result=collect(config, previous)
            self.assertEqual(result['facilities'],[row])
            self.assertEqual(result['sources'][0]['url'], NT_DIRECTORY)
            self.assertEqual(result['checked_at'],stamp)
            with self.assertRaises(NWTDirectoryMoved):
                collect(config,None)
            with self.assertRaises(ValueError):
                collect(config,dict(previous,facilities=[]))
        with tempfile.TemporaryDirectory() as tmp,patch('refresh.ROOT',Path(tmp)):
            (Path(tmp)/'web').mkdir()
            write_capture(result)
            status=json.loads((Path(tmp)/'web/data/status.json').read_text())
            self.assertEqual(status['retained_sources'],['nt'])
            self.assertEqual(status['sources'][0]['check_failed_at'],'directory_moved')
            self.assertEqual(status['sources'][0]['checked_at'],stamp)
