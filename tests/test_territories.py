import hashlib
from html import escape
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from communities import build_guides, local_key
from territories import (NT_HEADERS, NT_REPEATED_PROFILE, ROOT, YT_PANES, collect_source, nt_index,
                         nt_inventory, nt_profile, northwest, nunavut, yukon)


def yt_page():
    html = '<div class="node-date-modified">Last updated: 2026-10-01</div>'
    for index, pane in enumerate(YT_PANES):
        html += (f'<div id="{pane}"><h3>{"Old Crow" if index == 2 else "Riverdale"}</h3>'
                 f'<h4>Example {index}:</h4><ul><li>Licensed for 6 children: infants and older</li>'
                 '<li>Address: Box 42, Y0B 1N0</li><li>Phone: 867-555-0100</li></ul></div>')
    return html


def nt_page(number, name='Example', status='Open'):
    return ('<table class="views-table"><tr>' + ''.join('<th>'+h+'</th>' for h in NT_HEADERS) + '</tr>'
            f'<tr><td><a href="/en/content/{name.lower()}">{name}</a></td><td>Yellowknife</td>'
            f'<td>{status}</td><td>Yes</td></tr></table><li class="pager-current">{number + 1}</li>'
            '<li class="pager-last"><a href="/en/childcare?page=1">Last</a></li>')


def nt_html(**overrides):
    fields = {'location': 'Yellowknife', 'status': 'Open', 'opt-in': 'Yes',
              'cce-type-of-program': 'Family Day Home', 'contact-name': 'Private contact name'}
    fields.update(overrides)
    return '<h1>Example</h1>' + ''.join(f'<div class="field-name-field-{k}"><div class="field-item">{escape(v)}</div></div>' for k, v in fields.items())


def nu_fixture():
    docs = []
    for region in ('Iqaluit', 'Kivalliq', 'Qikiqtani', 'Kitikmeot'):
        docs.append({'region': region, 'url': f'https://www.gov.nu.ca/{region}.pdf',
                     'edition': '04-02-2026 (as printed)', 'sha256': hashlib.sha256(b'reviewed PDF').hexdigest(),
                     'reviewed_rows': 1, 'providers': [{'name': 'Preschool & infant daycare', 'city': region,
                     'street': 'Box 10', 'postal': 'X0A 0A0', 'phone': '979-0100 / 581-555-0101', 'email': 'office@example.ca'}]})
    html = ''.join(f'<a href="{d["url"]}">{d["region"]}: Licensed Child Care Centres</a>' for d in docs)
    return {'documents': docs}, html


class TerritoryTests(unittest.TestCase):
    def test_yukon_sections_neighbourhoods_and_explicit_ages(self):
        rows, detail = yukon(yt_page(), {'url': 'https://yukon.ca/en/find-child-care'})
        self.assertEqual([r['city'] for r in rows], ['Whitehorse', 'Whitehorse', 'Old Crow'])
        self.assertEqual(rows[1]['type'], 'Family day home')
        self.assertEqual(rows[0]['age_range'], 'infants and older')
        self.assertEqual(rows[0]['ages'], {'infant': True, 'under36': True})
        self.assertIsNone(rows[0]['vacancy'])
        self.assertEqual(rows[0]['address_kind'], 'Mailing address')
        self.assertEqual(detail['source_updated'], '2026-10-01')

    def test_yukon_new_provider_in_supported_section_is_collected(self):
        html = yt_page().replace('<h4>Example 0:', '<h4>Whistle Bend</h4><h4>Example 0:')
        rows, _ = yukon(html, {'url': 'https://yukon.ca/en/find-child-care'})
        self.assertEqual(rows[0]['area'], 'Whistle Bend')
        self.assertEqual(rows[0]['city'], 'Whitehorse')
        self.assertEqual(local_key('Délı̨ne'), 'deline')
        for bad in (html.replace('nav-family-day-homes', 'gone'), html.replace('Licensed for 6', 'Places: 6'),
                    html.replace('Phone: 867-555-0100', 'Closed temporarily'), html.replace('2026-10-01', '2026-99-99')):
            with self.subTest(bad=bad), self.assertRaises(ValueError): yukon(bad, {'url': 'https://example.ca'})

    def test_nwt_follows_all_pages_and_checks_unique_profile_urls(self):
        source = {'endpoint': 'https://www.ece.gov.nt.ca/en/childcare'}
        with patch('territories.download', side_effect=[nt_page(0).encode(), nt_page(1, 'Second').encode()]):
            rows = nt_inventory(source)
        self.assertEqual([r['name'] for r in rows], ['Example', 'Second'])
        for last in (nt_page(1), nt_page(0, 'Second'), nt_page(1, 'Second').replace('Location', 'Place')):
            with patch('territories.download', side_effect=[nt_page(0).encode(), last.encode()]), self.assertRaises(ValueError): nt_inventory(source)

    def test_nwt_unpublished_contacts_and_unknown_services_stay_absent(self):
        listing = {'name': 'Example', 'city': 'Yellowknife', 'status': 'Open', 'ccfr': 'Yes', 'url': 'https://www.ece.gov.nt.ca/en/content/example'}
        row = nt_profile(nt_html(), listing)
        self.assertEqual(row['address'], 'Yellowknife, NT')
        self.assertEqual(row['phone'], '')
        self.assertEqual(row['ages'], {})
        self.assertIsNone(row['vacancy'])
        self.assertIsNone(row['coordinates'])
        self.assertEqual(row['ccfr'], 'Yes')
        self.assertNotIn('Private contact name', json.dumps(row))
        with self.assertRaisesRegex(ValueError, 'disagree'):
            nt_profile(nt_html(location='Hay River'), listing)

    def test_nwt_rejects_unreviewed_status_and_offsite_links(self):
        for html in (nt_page(0, status='Unknown'), nt_page(0).replace('/en/content/example', 'https://other.example/profile'),
                     nt_page(0).replace('</table>', ''), nt_page(0).replace('/en/childcare?page=1', 'https://other.example/?page=1')):
            with self.subTest(html=html), self.assertRaises(ValueError): nt_index(html, 'https://www.ece.gov.nt.ca/en/childcare', 0)

    def test_nwt_reviewed_duplicate_conflict_is_visible_and_not_double_counted(self):
        listings = [{'name': 'Example', 'city': 'Yellowknife', 'status': 'Open', 'ccfr': ccfr,
                     'url': NT_REPEATED_PROFILE} for ccfr in ('Yes', 'Free for families')]
        profile = nt_html().replace('<div class="field-item">Yes</div>', '<div class="field-item">Yes</div><div class="field-item">Free for families</div>')
        with patch('territories.nt_inventory', return_value=listings), patch('territories.download', return_value=profile.encode()):
            rows, detail = northwest({})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['ccfr'], '')
        self.assertIn('conflicting subsidy', rows[0]['ccfr_note'])
        self.assertEqual(detail['duplicate_source_rows'], 1)
        self.assertEqual(detail['source_rows'], 2)
        self.assertEqual(detail['closed_records_excluded'], 0)

    def test_last_attempt_timeout_remains_a_transient_failure_without_more_retries(self):
        from territories import TransientFailure, download
        from urllib.error import URLError
        for error in (TimeoutError(), URLError(TimeoutError())):
            with patch('territories.urlopen', side_effect=error) as fetch:
                with self.assertRaises(TransientFailure):
                    download('https://example.ca', retry=False)
                self.assertEqual(fetch.call_count, 1)

    @patch('territories.time.sleep')
    def test_gateway_disconnect_retries_before_retaining_the_verified_capture(self, sleep):
        from http.client import RemoteDisconnected, IncompleteRead
        from territories import TransientFailure, download
        for error in (RemoteDisconnected('closed'), IncompleteRead(b'partial')):
            with patch('territories.urlopen', side_effect=error) as fetch:
                with self.assertRaises(TransientFailure):
                    download('https://example.ca')
                self.assertEqual(fetch.call_count, 3)
        self.assertEqual(sleep.call_count, 4)
        with patch('territories.urlopen') as fetch:
            fetch.return_value.__enter__.return_value.read.side_effect = [IncompleteRead(b'partial'), b'complete']
            self.assertEqual(download('https://example.ca'), b'complete')
            self.assertEqual(fetch.call_count, 2)

    def test_nwt_final_gateway_retry_must_still_return_a_complete_profile(self):
        from territories import TransientFailure, SourceUnavailable
        listings = [dict(name='Example', city='Yellowknife', status='Open', ccfr='Yes',
                         url='https://www.ece.gov.nt.ca/en/content/example')]
        with patch('territories.nt_inventory', return_value=listings):
            with patch('territories.download', side_effect=[TransientFailure(), nt_html().encode()]) as fetch:
                self.assertEqual(len(northwest({})[0]), 1)
                fetch.assert_called_with(listings[0]['url'], retry=False)
            with patch('territories.download', side_effect=TransientFailure()) as fetch:
                with self.assertRaises(TransientFailure): northwest({})
                self.assertEqual(fetch.call_count, 2)
            with patch('territories.download', side_effect=SourceUnavailable('403')) as fetch:
                with self.assertRaises(SourceUnavailable): northwest({})
                self.assertEqual(fetch.call_count, 1)

    def test_nwt_inventory_change_during_profiles_stops_collection(self):
        listings = [{'name': 'Example', 'city': 'Yellowknife', 'status': 'Open', 'ccfr': 'Yes',
                     'url': 'https://www.ece.gov.nt.ca/en/content/example'}]
        with patch('territories.nt_inventory', side_effect=[listings, []]), patch('territories.download', return_value=nt_html().encode()), self.assertRaisesRegex(ValueError, 'changed during'):
            northwest({})

    def test_nunavut_exact_reviewed_editions_keep_dates_and_unknowns(self):
        reviewed, html = nu_fixture()
        def download(url): return html.encode() if url == 'https://www.gov.nu.ca/list' else b'reviewed PDF'
        with patch('territories.download', side_effect=download): rows, details = nunavut({'endpoint': 'https://www.gov.nu.ca/list'}, reviewed)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]['phone'], '867-979-0100 / 581-555-0101')
        self.assertEqual(rows[0]['source_phone'], '979-0100 / 581-555-0101')
        self.assertEqual(rows[0]['ages'], {})  # Program names are not licensed age fields.
        self.assertIsNone(details['source_updated'])
        self.assertEqual(rows[1]['address_kind'], 'Mailing address')
        self.assertEqual(rows[1]['source_edition'], '04-02-2026 (as printed)')
        self.assertIsNone(rows[1]['coordinates'])

    def test_nunavut_changed_file_or_document_set_requires_review(self):
        reviewed, html = nu_fixture()
        for changed in (html.replace('Iqaluit.pdf', 'Iqaluit-new.pdf'), html.replace('Iqaluit:', 'Gone:')):
            with patch('territories.download', return_value=changed.encode()), self.assertRaises(ValueError): nunavut({'endpoint': 'https://www.gov.nu.ca/list'}, reviewed)
        with patch('territories.download', side_effect=[html.encode(), b'changed PDF']), self.assertRaisesRegex(ValueError, 'visually review'):
            nunavut({'endpoint': 'https://www.gov.nu.ca/list'}, reviewed)

    def test_territorial_reuse_permission_is_checked(self):
        source = {'id': 'nu', 'licence_url': 'https://www.gov.nu.ca/en/copyright'}
        with patch('territories.download', return_value=b'Permission has changed'), self.assertRaisesRegex(ValueError, 'permission changed'): collect_source(source)

    def test_reviewed_nunavut_contacts_and_counts(self):
        data = json.loads((ROOT / 'data/nunavut-reviewed.json').read_text())
        self.assertEqual([d['reviewed_rows'] for d in data['documents']], [11, 10, 15, 19])
        records = {r['name']: r for d in data['documents'] for r in d['providers']}
        self.assertEqual(records['Little Lamb Childcare']['email'], 'littlelamb1605@gmail.com')
        self.assertEqual(records['Naujaat Daycare']['phone'], '431-323-7888')
        self.assertEqual(records['Ivvavik Daycare']['postal'], 'X0A 0G0')  # Retain publisher's unusual code.

    def test_new_territorial_community_builds_without_fake_age_or_vacancy_counts(self):
        reviewed, html = nu_fixture()
        with patch('territories.download', side_effect=lambda url: html.encode() if url.endswith('/list') else b'reviewed PDF'):
            rows, detail = nunavut({'endpoint': 'https://www.gov.nu.ca/list'}, reviewed)
        source = {**detail, 'id': 'nu', 'province_name': 'Nunavut', 'name': 'Nunavut directory',
                  'url': 'https://www.gov.nu.ca/list', 'licence': 'Permission', 'licence_url': 'https://www.gov.nu.ca/copyright',
                  'attribution': 'Copyright © Government of Nunavut',
                  'checked_at': '2026-11-20T00:00:00Z', 'check_status': 'retained'}
        with tempfile.TemporaryDirectory() as temp:
            stage = Path(temp); (stage/'data').mkdir()
            (stage/'config.json').write_text(json.dumps({'community_guides': {'NU': {'Region': ['Kivalliq', 'Empty']}}}))
            (stage/'data/latest.json').write_text(json.dumps({'sources': [source], 'facilities': rows, 'checked_at': '2026-11-29'}))
            build_guides(stage, {'url': '/carecompass/'}, True)
            page = (stage/'records/nu-kivalliq/index.html').read_text()
            self.assertIn('Directory checked 2026-11-20', page)
            self.assertIn('latest source check could not complete', page)
            self.assertNotIn('Directory checked 2026-11-29', page)
            self.assertIn('Mailing address', page)
            self.assertIn('04-02-2026 (as printed)', page)
            self.assertIn('Copyright © Government of Nunavut', page)
            self.assertIn('tel:+18679790100', page)
            self.assertNotIn('Which ages do providers list?', page)
            self.assertNotIn('nu-empty', (stage/'sitemap.xml').read_text())
