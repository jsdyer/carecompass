import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from refresh import get


class SourceRetryTests(unittest.TestCase):
    @patch('directory_http.time.sleep')
    def test_provincial_download_retries_short_reads_but_never_denials_or_oversize(self, sleep):
        from http.client import RemoteDisconnected
        from west_central import download
        url = 'https://example.com/directory'
        short = io.BytesIO(b'partial')
        short.length = 100
        with patch('west_central.urlopen', side_effect=[short, RemoteDisconnected(), io.BytesIO(b'complete')]) as fetch:
            self.assertEqual(download(url), b'complete')
            self.assertEqual(fetch.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [2, 4])
        with patch('west_central.urlopen', side_effect=HTTPError(url, 403, 'Forbidden', {}, None)) as fetch:
            with self.assertRaises(HTTPError):
                download(url)
            self.assertEqual(fetch.call_count, 1)
        with patch('west_central.MAX_FILE_BYTES', 2), patch('west_central.urlopen', return_value=io.BytesIO(b'abc')) as fetch:
            with self.assertRaisesRegex(ValueError, 'budget'):
                download(url)
            self.assertEqual(fetch.call_count, 1)

    @patch('directory_http.time.sleep')
    def test_manitoba_does_not_parse_a_truncated_response_even_if_json_is_valid(self, sleep):
        from manitoba import Finder
        from urllib.error import URLError
        url = 'https://example.com/directory'
        def truncated(*args, **kwargs):
            response = io.BytesIO(b'{"recordCount": 900}')
            response.length = 100
            return response
        with patch('manitoba.build_opener') as opener, self.assertRaises(URLError):
            opener.return_value.open.side_effect = truncated
            Finder({'url': url})
        self.assertEqual(opener.return_value.open.call_count, 3)

    @patch('territories.time.sleep')
    def test_territorial_silent_truncation_retries(self, sleep):
        from territories import download
        short = io.BytesIO(b'partial')
        short.length = 100
        with patch('territories.urlopen', side_effect=[short, io.BytesIO(b'complete')]):
            self.assertEqual(download('https://example.com/directory'), b'complete')
        sleep.assert_called_once_with(2)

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

class BCOpenMapsTests(unittest.TestCase):
    def setUp(self):
        from refresh import BC_FIELDS, BC_LAYER
        row = dict.fromkeys(BC_FIELDS)
        row.update(SEQUENCE_ID=1, FACILITY_ID='23', OCCUPANT_NAME='Example')
        self.feature = dict(type='Feature', id=BC_LAYER+'.fid-1', properties=row)
        self.data = dict(type='FeatureCollection', features=[self.feature],
                         totalFeatures=1, numberMatched=1, numberReturned=1)

    def test_server_outage_uses_complete_second_inventory_after_licence_check(self):
        from refresh import collect_one
        from territories import SourceUnavailable
        source = dict(id='bc', endpoint='query', licence_metadata='catalogue')
        licence = {'result': dict(license_id='2', license_title='Open Government Licence - British Columbia')}
        with patch('refresh.get', side_effect=[licence, SourceUnavailable(), self.data]):
            rows, detail = collect_one(source)
        self.assertEqual([r['id'] for r in rows], ['bc-23'])
        self.assertEqual(detail['collection_method'], 'openmaps_wfs')

    def test_incomplete_wrong_layer_missing_fields_and_duplicate_ids_stop_publication(self):
        from refresh import bc_openmaps
        incomplete = dict(self.feature['properties'])
        del incomplete['VACANCY_IND']
        cases = [dict(numberMatched=2), dict(features=[dict(self.feature, id='Other.1')]),
                 dict(features=[dict(self.feature, properties=incomplete)]),
                 dict(features=[self.feature]*2, totalFeatures=2, numberMatched=2, numberReturned=2)]
        for changes in cases:
            with patch('refresh.get', return_value=dict(self.data, **changes)), self.assertRaises(ValueError):
                bc_openmaps()
