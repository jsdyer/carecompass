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

    def test_bc_arcgis_retries_server_errors_inside_http_success(self):
        from territories import SourceUnavailable
        url = 'https://delivery.maps.gov.bc.ca/arcgis/rest/services/mpcm/bcgwpub/MapServer/700/query'
        def failed(): return io.BytesIO(b'{"error":{"code":500,"message":"Error performing query operation"}}')
        with patch('refresh.time.sleep'):
            with patch('refresh.urllib.request.urlopen', side_effect=[failed(), io.BytesIO(b'{"objectIds":[1]}')]):
                self.assertEqual(get(url), {'objectIds': [1]})
            with patch('refresh.urllib.request.urlopen', side_effect=[failed() for _ in range(3)]) as fetch:
                with self.assertRaisesRegex(SourceUnavailable, 'API error 500'): get(url)
                self.assertEqual(fetch.call_count, 3)
            with patch('refresh.urllib.request.urlopen', return_value=io.BytesIO(b'{"error":{"code":400}}')):
                with self.assertRaises(ValueError): get(url)
            with patch('refresh.urllib.request.urlopen', return_value=failed()):
                with self.assertRaises(ValueError): get('https://example.com/other')

    def test_access_denial_is_returned_without_retry(self):
        url = 'https://example.com/directory'
        failure = HTTPError(url, 403, 'Forbidden', {}, None)
        with patch('refresh.urllib.request.urlopen', side_effect=failure) as fetch, self.assertRaises(HTTPError):
            get(url)
        self.assertEqual(fetch.call_count, 1)

    def test_territorial_gateway_gets_one_delayed_retry_but_denials_stop(self):
        from territories import download, SourceUnavailable
        url = 'https://example.com/directory'
        gateway = HTTPError(url, 504, 'Gateway Timeout', {}, None)
        denied = HTTPError(url, 403, 'Forbidden', {}, None)
        with patch('territories.urlopen', side_effect=[gateway] * 3 + [io.BytesIO(b'complete')]), patch('territories.time.sleep') as wait:
            self.assertEqual(download(url), b'complete')
            self.assertEqual([call.args[0] for call in wait.call_args_list], [2, 4, 20])
        for error, attempts in [(denied, 1), (gateway, 4)]:
            with patch('territories.urlopen', side_effect=error) as fetch, patch('territories.time.sleep'):
                with self.assertRaises(SourceUnavailable):
                    download(url)
                self.assertEqual(fetch.call_count, attempts)
