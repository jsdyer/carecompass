from copy import deepcopy
from html import escape
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from pei import FIELDS, reviewed_records
from refresh import collect, write_capture
from saskatchewan import directory, collect_source


def sk_item(name='Example Centre', categories='Centre', address='10 Main Street, Regina, SK, S4P 1A1', phone='306-555-0100'):
    return f'<li>{escape(categories)}<br/> <strong>{escape(name)}</strong><br/> {escape(address)}<br/> {phone} | <a href="https://maps.google.com/">Get Directions</a> </li>'


def sk_page(*items):
    return f'<html><div class="nb-results">{len(items):,} results (0.01 seconds)</div><div class="map-result"><ul>' + ''.join(items) + '</ul></div></html>'


def pe_capture():
    return {'schema': 1, 'url': 'https://peichildcareregistry.com/search.php',
            'reviewed_at': '2026-01-01T00:00:00Z', 'fields': FIELDS,
            'source_rows': 2, 'page_sizes': [2], 'home_records_excluded': 1,
            'centres': [['L123', 'Example', 'Early Years Centres', '10 MAIN ST, CHARLOTTETOWN',
                         '902-555-0100', '2 Years, 4 Years', '7:30am - 5:30pm', 'Part Time, Alternate Hours']]}


class ProvinceTests(unittest.TestCase):
    sk = {'id': 'sk', 'url': 'https://www.saskatchewan.ca/finder', 'endpoint': 'https://www.saskatchewan.ca/finder',
          'minimum_records': 1, 'licence_url': 'https://www.saskatchewan.ca/copyright'}
    pe = {'id': 'pe', 'endpoint': 'https://peichildcareregistry.com/search.php',
          'minimum_records': 1, 'refresh_method': 'browser_review'}

    def test_saskatchewan_excludes_homes_and_unclassified_before_persisting(self):
        rows, details = directory(sk_page(sk_item(), sk_item('Private citizen', 'Home', 'Secret home address'),
                                         sk_item('Unclassified citizen', 'Francophone')), self.sk)
        self.assertEqual(len(rows), 1)
        self.assertNotIn('Private citizen', json.dumps(rows))
        self.assertNotIn('Secret home address', json.dumps(rows))
        self.assertEqual(details['home_records_excluded'], 1)
        self.assertEqual(details['unclassified_records_excluded'], 1)
        self.assertEqual(rows[0]['ages'], {})
        self.assertIsNone(rows[0]['vacancy'])
        self.assertIsNone(rows[0]['capacity'])
        self.assertIsNone(rows[0]['coordinates'])

    def test_saskatchewan_infant_hours_and_exact_source_words(self):
        row = directory(sk_page(sk_item(categories='Centre, Accepts infants 6 weeks - 18 months, Extended hours, Francophone')), self.sk)[0][0]
        self.assertEqual(row['ages'], {'under36': True, 'infant': True})
        self.assertEqual(row['age_range'], 'infants 6 weeks - 18 months')
        self.assertEqual(row['operating'], {})  # Extended hours does not prove overnight/early/late.
        self.assertEqual(row['languages'], 'French')
        overnight = directory(sk_page(sk_item(categories='Centre, 24 hours')), self.sk)[0][0]
        self.assertEqual(overnight['operating'], {'overnight': True})

    def test_saskatchewan_address_parsing_uses_care_address_not_mailing_address(self):
        for address in ('10 Main Street, Saskatoon, SK, S7H 3K4 (Mailing: 20 Other St, Regina, SK, S4P 1A1)',
                        '203 Whiteshore Crescent (Mailing: 2809 Early Drive) Saskatoon, SK, S7H 3K4'):
            row = directory(sk_page(sk_item(address=address)), self.sk)[0][0]
            self.assertEqual(row['city'], 'Saskatoon')
            self.assertEqual(row['postal'], 'S7H 3K4')
            self.assertEqual(row['address'], address)

    def test_sk_interactive_registry_requires_reviewed_shell_terms_and_baseline(self):
        terms = b"""materials may be reproduced for non-commercial purposes.
        identifiable information about private citizens may only be used with the individual's permission"""
        shell = b"""<html><title>Regulated Child Care Facilities in Your Community</title>
        <script>window.kbServiceRegistry = {registryID: '{1BAD8D1A-0A1F-46B1-B8D8-C58AA81DCA8E}'}</script>
        <div class="section-service-registry"></div>
        <script src="/assets/GoS/js/service-registry.min.js?v=123"></script></html>"""
        rows, _ = directory(sk_page(sk_item()), self.sk)
        stamp = '2026-12-14T07:42:53+00:00'
        prior = {'facilities': rows, 'sources': [dict(self.sk, record_count=1, checked_at=stamp)]}
        config = {'sources': [self.sk]}
        with patch('saskatchewan.download', side_effect=[terms, shell]), patch('refresh.print'):
            result = collect(config, prior)
        self.assertEqual(result['checked_at'], stamp)
        self.assertEqual(result['facilities'], rows)
        self.assertEqual(result['retained_sources'], ['sk'])
        self.assertEqual(result['sources'][0]['check_failed_at'], 'interactive_registry')
        for text, page, baseline in [
                (terms, shell, None), (terms, shell, dict(prior, facilities=[])), (b'changed', shell, prior),
                (terms, shell.replace(b'1BAD8D1A',b'00000000'), prior),
                (terms, shell.replace(b'</html>',b''), prior),
                (terms, shell.replace(b'</div>',b'<li>partial result</li></div>'), prior),
                (terms, shell.replace(b'</html>',b'<div class="map-result"></div></html>'), prior),
                (terms, shell.replace(b'service-registry.min.js',b'unknown.js'), prior)]:
            with patch('saskatchewan.download', side_effect=[text, page]), self.assertRaises(ValueError):
                collect(config, baseline)

    def test_saskatchewan_completeness_changed_categories_and_duplicates_fail(self):
        html = sk_page(sk_item())
        for bad in (html.replace('1 results', '2 results'), html.replace('</html>', ''),
                    sk_page(sk_item(categories='New type')), sk_page(sk_item(), sk_item()),
                    sk_page(sk_item(categories='Centre, Home'))):
            with self.subTest(bad=bad), self.assertRaises(ValueError): directory(bad, self.sk)
        with patch('saskatchewan.download', return_value=b'Permission removed'), self.assertRaisesRegex(ValueError, 'reuse terms'):
            collect_source(self.sk)

    def test_reviewed_saskatchewan_duplicate_keeps_both_phones_and_unknown_city(self):
        name = 'H.O.P. Early Learning Center'
        rows, stats = directory(sk_page(sk_item(name, address='Blk C NW 07-49-26-W2 ( Hwy #3)', phone='306-988-5852'),
                                      sk_item(name, address='Blk C NW 07-49-26-W2', phone='306-730-0461')), self.sk)
        self.assertEqual(len(rows), 1)
        self.assertEqual(stats['duplicate_source_rows'], 1)
        self.assertEqual(rows[0]['city'], '')
        self.assertIn('306-730-0461', rows[0]['phone'])
        self.assertIn('306-988-5852', rows[0]['phone'])
        self.assertIn('different phone', rows[0]['contact_note'])

    def test_pei_age_groups_do_not_invent_toddler_or_opening_information(self):
        rows, info = reviewed_records(pe_capture(), self.pe)
        self.assertEqual(rows[0]['ages'], {'under36': True, 'preschool': True})
        self.assertEqual(rows[0]['programs'], {})  # Part time is not part-day.
        self.assertEqual(rows[0]['operating'], {})
        self.assertEqual(info['checked_at'], pe_capture()['reviewed_at'])
        self.assertIsNone(rows[0]['vacancy'])
        self.assertIsNone(rows[0]['capacity'])
        self.assertEqual(rows[0]['official_url'], 'https://peichildcareregistry.com/centredetails.php?CentreID=L123')

    def test_pei_missing_ages_malformed_phone_and_home_categories(self):
        data = pe_capture(); data['centres'][0][5] = 'Not Specified'; data['centres'][0][4] = '902-555-01001'
        row = reviewed_records(data, self.pe)[0][0]
        self.assertEqual(row['ages'], {})
        self.assertEqual(row['phone'], '')
        self.assertIn('official profile', row['contact_note'])
        data['centres'][0][2] = 'Family Home Centre'
        with self.assertRaises(ValueError): reviewed_records(data, self.pe)

    def test_pei_truncated_duplicate_future_and_unknown_captures_fail(self):
        mutations = [lambda d: d.update(page_sizes=[10]), lambda d: d.update(reviewed_at='2999-01-01T00:00:00Z'),
                     lambda d: d['centres'][0].__setitem__(5, 'New age band'),
                     lambda d: d.update(centres=d['centres'] * 2, home_records_excluded=0),
                     lambda d: d['fields'].append('private_field')]
        for change in mutations:
            data = deepcopy(pe_capture()); change(data)
            with self.subTest(data=data), self.assertRaises(ValueError): reviewed_records(data, self.pe)

    def test_browser_review_date_never_advances_during_daily_collection(self):
        rows, detail = reviewed_records(pe_capture(), self.pe)
        sk_rows, _ = directory(sk_page(sk_item()), self.sk)
        with patch('refresh.collect_one', side_effect=[(rows, detail), (sk_rows, dict(self.sk, record_count=len(sk_rows)))]):
            result = collect({'sources': [self.pe, self.sk]})
        self.assertEqual(result['checked_at'], pe_capture()['reviewed_at'])
        self.assertEqual(result['sources'][0]['check_status'], 'reviewed')
        with tempfile.TemporaryDirectory() as tmp, patch('refresh.ROOT', Path(tmp)):
            (Path(tmp) / 'web').mkdir()
            write_capture(result)
            status = json.loads((Path(tmp) / 'web/data/status.json').read_text())
        self.assertEqual(status['reviewed_sources'], {'pe': pe_capture()['reviewed_at']})
        self.assertEqual(status['automated_checked_at'], result['sources'][1]['checked_at'])
        self.assertNotEqual(status['automated_checked_at'], status['checked_at'])

    def test_pei_capture_is_expandable_beyond_initial_rows(self):
        data = pe_capture(); other = list(data['centres'][0]); other[0] = 'L124'; other[1] = 'New Centre'
        data['centres'].append(other); data.update(source_rows=3, page_sizes=[3])
        self.assertEqual(len(reviewed_records(data, self.pe)[0]), 2)
