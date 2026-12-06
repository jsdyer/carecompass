from pathlib import Path
import hashlib
import io
import json
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import funding


class FundingTests(unittest.TestCase):
    def test_local_suggestions_follow_school_districts(self):
        links=funding.region_links(ROOT/'web')
        self.assertTrue(links['langley'].endswith('region=Fraser+Valley'))
        self.assertTrue(links['surrey'].endswith('region=Metro'))
        data=json.loads((ROOT/'web'/funding.PATH/'rates.json').read_text())
        self.assertEqual(len(data['regions']),6)
        self.assertEqual(data['regions']['Metro']['Group'][0],[1848,2090,55])
        for row in data['regions'].values():
            for kind,caps in data['caps'].items():
                self.assertEqual(len(row[kind]),len(caps))
                self.assertEqual(len(caps),len(data['ages']))
                for median,benchmark,limit in row[kind]:
                    self.assertLessEqual(median,benchmark)
                    self.assertLess(abs(median*.03-limit),.51)

    @patch('funding.urlopen')
    def test_source_changes_and_outages(self,open_url):
        data={'url':'https://example.org/test.pdf','sha256':hashlib.sha256(b'old').hexdigest()}
        open_url.side_effect=[io.BytesIO(b'old'),io.BytesIO(b'new'),TimeoutError()]
        self.assertEqual([funding.check(data) for _ in range(3)],['matched','changed','unavailable'])
