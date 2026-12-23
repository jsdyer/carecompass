"""Verify the GNWT successor directory and keep older records intact on gaps."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from gnwt import inventory, northwest, profile, NT_DIRECTORY, NT_TERMS, SourceUnavailable
from refresh import retained_source
from territories import NT_LEGACY

SITE = dict(id='nt', endpoint=NT_DIRECTORY, licence_url=NT_TERMS, minimum_records=1)
KEY = '/childcare-establishment/'
TOWN = '/elcc/licensed-programs?f%5B0%5D=location%3A1'
KIND = '/elcc/licensed-programs?f%5B0%5D=type%3A1437'


def field(name, value):
    return f'<div class="field--name-field-{name}"><div class="field__item">{value}</div></div>'


FIELDS = field('location','Town') + field('program-type','Centre-based')


def directory(names):
    rows = ''.join(f'<div class="views-row"><h2 class="teaser-title"><a href="{KEY+name}">{name}</a></h2>{FIELDS}</div>' for name in names)
    return f"""<div class="summary-wrapper">Displaying 1 - 3 of 3</div>
    <div class="block-facet-block--location"><a href="{TOWN}" data-drupal-facet-item-count="3">Town (3)</a></div>
    <a href="{KIND}" data-drupal-facet-item-count="3">Centre-based (3)</a>{rows}""".encode()


def example(url):
    if url == NT_DIRECTORY:return directory('aab')
    if url.endswith(TOWN):return directory('bbc')
    if url.endswith(KIND):return directory('abc')
    name = url.split('/')[-1]
    status = 'Closed' if name == 'b' else 'Open'
    return (f'<link rel="canonical" href="{url}"><link rel="shortlink" href="https://gnwt.ca/node/{ord(name)}">'
            f'<h1>{name}</h1>'+FIELDS+field('status',status)+field('contact-name','Private person')
            +field('number','867-555-0101')+field('number','867-555-0102')).encode()


class GNWT(unittest.TestCase):
    def test_two_incomplete_searches_can_cover_the_full_inventory(self):
        rows, evidence = northwest(SITE,example)
        self.assertEqual([row['name'] for row in rows],['a','c'])
        self.assertEqual(len({r['id'] for r in rows}),2)
        self.assertEqual(evidence['source_rows'],3)
        self.assertEqual(evidence['closed_records_excluded'],1)
        self.assertEqual(evidence['directory_comparison']['shared'],1)
        self.assertEqual(rows[0]['phone'],'867-555-0101 / 867-555-0102')
        self.assertEqual(rows[0]['address'],'Town, NT')
        self.assertNotIn('Private person',str(rows))

    def test_reconcile_type_filter_without_lowering_threshold(self):
        listings, counts = inventory(lambda url: directory('bbb') if url.endswith(TOWN) else example(url))
        self.assertEqual((len(listings),counts['supplemental']),(3,1))
        with self.assertRaises(SourceUnavailable):
            inventory(lambda url: directory('aab'))

    def test_reject_conflicts_closed_identity_reuse_and_changed_inventory(self):
        for old,new in [(b'/node/98',b'/node/97'),(b'>Open<',b'>Maybe<'),
                        (b'<h1>a</h1>',b'<h1>another</h1>')]:
            with self.assertRaises(ValueError):
                northwest(SITE,lambda url:example(url).replace(old,new))
        with patch('gnwt.inventory',side_effect=[inventory(example),({}, {})]):
            with self.assertRaises(SourceUnavailable): northwest(SITE,example)

    def test_legacy_retention_only_during_reviewed_transition(self):
        source=dict(id='nt',endpoint=NT_LEGACY,licence_url='https://www.gov.nt.ca/terms',
                    record_count=1,checked_at='2026-12-10T12:00:00Z')
        previous=dict(sources=[source], facilities=[dict(source='nt',name='Example',id='nt-1')])
        _,detail=retained_source(SITE,previous,SourceUnavailable(),'2026-12-20T12:00:00Z')
        self.assertEqual(detail['checked_at'],source['checked_at'])
        self.assertEqual(detail['endpoint'],source['endpoint'])
        with self.assertRaises(SourceUnavailable):
            retained_source(dict(SITE,endpoint='https://example.net'),previous,SourceUnavailable(),'2026-12-20T12:00:00Z')
