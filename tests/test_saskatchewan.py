"""Synthetic public registry responses. Never use live home-provider details in tests."""
from copy import deepcopy
from pathlib import Path
import json
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import refresh
import saskatchewan as sk

SOURCE = {'id':'sk', 'url':'https://example.org/finder', 'endpoint':'https://example.org/finder',
          'minimum_records':2, 'licence_url':'https://example.org/terms'}
STAMP = '2025-12-14T07:42:53+00:00'
CENTRE = 'c' * 32


def centre(i):
    def tags(field, names):
        return {'name':field, 'targetItems':[{'name':x} for x in names]}
    return {'item':{'id':'{00000000-0000-0000-0000-%012d}' % i,'fields':[
        tags('Provider Type',['centre']), tags('Service Offering',['francophone','extended-hours']),
        tags('Additional Criteria',['6-weeks-to-17-months-infant','school-aged-spaces']),
        {'name':'Title','value':'Example Centre '+str(i)},
        {'name':'Address','value':f'{i} Example Street, Regina, SK, S4P 0A1'},
        {'name':'Phone1','value':'hidden number'}, {'name':'Longitude','value':'hidden coordinate'},
    ]}}


def page(kind, start, count=21):
    end = min(count,start + 20)
    groups = [{'item':{'name':name,'id':code.upper()},'count':total,'value':code}
              for name,code,total in [('centre',CENTRE,count),('home','d'*32,3)]]
    return {'results':{'totalCount':count if kind else count+3,
                       'items':[centre(i+1) for i in range(start,end)] if kind else [],
                       'pageInfo':{'startCursor':str(start+1),'endCursor':str(end),
                                   'hasNextPage':end<count,'hasPreviousPage':start>0}},
            'facets':[{'name':'provider_type','values':groups}]}


class RegistryTests(unittest.TestCase):
    def test_only_centre_pages_are_requested_and_rechecked(self):
        calls = []
        def fetch(kind, start):
            calls.append((kind,start))
            return page(kind,start)
        rows, counts = sk.registry_pages(SOURCE,fetch)
        self.assertEqual(calls,[(None,0),(CENTRE,0),(CENTRE,20),(CENTRE,0)])
        self.assertEqual((counts['source_rows'],counts['home_records_excluded'],len(rows)),(24,3,21))
        self.assertNotIn('hidden',json.dumps(rows))
        self.assertEqual(rows[0]['phone'],'')
        self.assertEqual(rows[0]['ages'],{'infant':True,'under36':True,'school':True})
        self.assertEqual(rows[0]['languages'],'French')
        self.assertEqual(rows[0]['operating'],{})
        self.assertIsNone(rows[0]['coordinates'])

    def test_default_search_only_requests_counts(self):
        with patch('saskatchewan.urlopen') as get:
            get.return_value.__enter__.return_value.read.return_value = json.dumps(
                {'data':{'searchExtended':page(None,0)}}).encode()
            sk.registry_search('not-a-key',sk.ROOT_ID,None,0)
            payload = json.loads(get.call_args.args[0].data)
            self.assertNotIn('fields(excludeStandardFields',payload['query'])
            self.assertEqual(payload['variables']['fieldsEquals'],[])
            sk.registry_search('not-a-key',sk.ROOT_ID,CENTRE,0)
            payload = json.loads(get.call_args.args[0].data)
            self.assertEqual(payload['variables']['fieldsEquals'],[{'name':'provider_type','values':[CENTRE]}])

    def test_changed_types_duplicates_page_truncation_or_shifts_fail(self):
        for problem in ['home','both','unknown','same_id','same_identity','short','changed','order','cursor','broken_total']:
            with self.subTest(problem=problem):
                pages = [page(None,0),page(CENTRE,0),page(CENTRE,20),page(CENTRE,0)]
                item = pages[2]['results']['items'][0]['item']
                tags = item['fields'][0]['targetItems']
                if problem == 'home': tags[0]['name']='home'
                if problem == 'both': tags.append({'name':'home'})
                if problem == 'unknown': item['fields'][1]['targetItems'][0]['name']='unknown'
                if problem == 'same_id': item['id']=centre(1)['item']['id']
                if problem == 'same_identity': item['fields']=centre(1)['item']['fields']
                if problem == 'short': pages[2]['results']['items'].clear()
                if problem == 'changed': pages[2]['facets'][0]['values'][1]['count']+=1
                if problem == 'order': pages[-1]['results']['items'].reverse()
                if problem == 'cursor': pages[1]['results']['pageInfo']['hasNextPage']=False
                if problem == 'broken_total': pages[0]['results']['totalCount']+=1
                with self.assertRaises(ValueError):
                    sk.registry_pages(SOURCE,lambda *_: pages.pop(0))

    def test_below_reviewed_minimum_raises_retention_signal(self):
        with self.assertRaises(sk.RegistryShell):
            sk.registry_pages(SOURCE, lambda *args:page(*args,count=1))

    def test_prior_numbers_require_same_full_identity_and_keep_original_date(self):
        rows, stats = sk.registry_pages(SOURCE,page)
        prior = deepcopy(rows)
        for r in prior: r.update(phone='306-555-0101')
        prior[1]['address'] += ' (previous mailing address)'
        prior[2]['name'] += ' North'
        prior[3]['phone'] += ' / 306-555-0102'
        for copy in (prior,rows):
            copy[4]['address']='Box 1, Regina, SK'
        old={'sources':[dict(SOURCE,checked_at=STAMP,record_count=21)],'facilities':prior}
        def refresh_once(old):
            with patch('refresh.collect_one',return_value=(deepcopy(rows),dict(SOURCE,**stats,record_count=21))):
                return refresh.collect({'sources':[SOURCE]},old)
        first = refresh_once(old)
        second = refresh_once(first)
        for actual in [first,second]:
            self.assertEqual(actual['sources'][0]['earlier_phone_count'],17)
            self.assertEqual(actual['sources'][0]['earlier_phone_checked_at'],STAMP)
            for row in actual['facilities']:
                if row['id'] in {r['id'] for r in prior[1:5]}:
                    self.assertFalse(row['phone'])
                else:
                    self.assertEqual(row['phone_checked_at'],STAMP)
                    self.assertIn(STAMP[:10],row['contact_note'])
