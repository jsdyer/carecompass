import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from refresh import get


class SourceRetryTests(unittest.TestCase):
    def test_temporary_source_error_retries_the_same_request(self):
        url = 'https://example.com/directory'
        failure = HTTPError(url, 503, 'Unavailable', {}, None)
        with patch('refresh.urllib.request.urlopen', side_effect=[failure, io.BytesIO(b'{"rows":[]}')]) as fetch, patch('refresh.time.sleep'):
            self.assertEqual(get(url), {'rows': []})
            self.assertEqual(fetch.call_args_list[0], fetch.call_args_list[1])

    def test_access_denial_is_returned_without_retry(self):
        url = 'https://example.com/directory'
        failure = HTTPError(url, 403, 'Forbidden', {}, None)
        with patch('refresh.urllib.request.urlopen', side_effect=failure) as fetch, self.assertRaises(HTTPError):
            get(url)
        self.assertEqual(fetch.call_count, 1)
