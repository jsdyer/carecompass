"""Exercise the real built app at its GitHub project subpath."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json, os, shutil, tempfile, threading
from playwright.sync_api import sync_playwright
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from communities import local_key
from ontario_phones import FINDER as ONTARIO_FINDER
ROOT=Path(__file__).resolve().parents[1]
class QuietHandler(SimpleHTTPRequestHandler):
 def log_message(self,*args):pass

def reveal_location(page):
 panel=page.locator('#place-panel')
 if panel.count() and not panel.evaluate("node=>node.open"):
  panel.locator('summary').click()

def fixture_capture(sample):
 # A small test directory needs its own totals and matching source metadata.
 counts={}
 for row in sample['facilities']:
  counts[row['source']]=counts.get(row['source'],0)+1
 return dict(sample,record_count=len(sample['facilities']),
             sources=[dict(source,record_count=counts[source['id']]) for source in sample['sources'] if source['id'] in counts],
             retained_sources=[s for s in sample.get('retained_sources',[]) if s in counts])

def check_location_and_archive(browser,base):
 page=browser.new_page(viewport={'width':320,'height':820})
 page.route('**/assets/tool-metrics.js',lambda route:route.fulfill(status=200,body=''))
 page.route('**/schoolcompass/data/communities.json', lambda route:route.fulfill(json=[['BC','Langley']]))
 errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 source=json.loads((ROOT/'web/data/latest.json').read_text())
 row=next(r for r in source['facilities'] if r['province']=='BC')
 sample=fixture_capture(dict(source,facilities=[
  dict(row,id='bc-east',postal='V3A 4G4',city='LANGLEY',name='East',ages={'under36':True},vacancy=True,vacancy_updated='2025-01-01',vacancy_by_age={'under36':True}),
  dict(row,id='bc-west',postal='V3A 4G2',city='Langley - BC',name='West',ages={'under36':False},vacancy=False,vacancy_updated='2025-02-01'),
  dict(row,id='bc-north',city='FORT LANGLEY',name='North',ages={'under36':True}),
  dict(row,id='bc-south',city='Surrey',address='1 Langley Street',name='South',ages={'under36':True})]))
 page.route('**/data/latest.*.compact.gz', lambda route:route.fulfill(status=404))
 page.route('**/data/latest.json*',lambda route:route.fulfill(json=sample))
 page.goto(base)
 page.wait_for_function("document.querySelector('#status').textContent.includes('Search a community')")
 assert not page.is_visible('#age') and not page.evaluate('document.querySelector("#filter-panel").open')
 assert page.locator('#query').bounding_box()['y'] < 600
 field=page.locator('#query').bounding_box()
 assert page.locator('#browse-regions').bounding_box()['y'] <= field['y']+field['height']+14
 reveal_location(page)
 assert page.is_visible('#age')
 page.click('#place-panel summary')
 page.click('#browse-regions')
 assert page.locator('#regions button').count()==1 and '4' in page.inner_text('#regions button')
 page.click('#regions button')
 assert page.locator('#results h2').count()==4 and page.is_hidden('#regions')
 page.click('#reset')
 assert page.locator('#examples button').count()==1
 assert page.inner_text('#examples button small')=='2'
 assert page.is_hidden('#saved-only')
 page.click('#examples button')
 assert page.locator('#results h2 a').first.get_attribute('href')=='?provider=bc-east#status'
 page.locator('#results h2 a').first.click()
 page.wait_for_selector('.single-record .card')
 assert page.locator('#results h2').all_inner_texts()==['East']
 assert page.is_visible('[data-shortlist="bc-east"]') and page.is_hidden('#narrow')
 assert page.evaluate("document.activeElement.id=='status' && document.documentElement.scrollWidth<=innerWidth")
 page.click('#all-in-town a')
 page.wait_for_selector('#results .card')
 assert page.locator('#results h2').all_inner_texts()==['East','West']
 for bad in ('bc-e','bc-east&provider=bc-west'):
  page.goto(base+'?provider='+bad+'#status')
  page.wait_for_selector('.single-record .notice')
  assert page.locator('#results .card').count()==0 and 'unavailable' in page.inner_text('#status')
 page.fill('#query','Surrey')
 assert 'provider=' not in page.url and 'Surrey' not in page.url
 assert page.locator('#results h2').all_inner_texts()==['South']
 page.click('#reset')
 page.click('#examples button')
 assert page.input_value('#community')=='bc-langley'
 page.fill('#query','Surrey')
 page.locator('#recovery').get_by_text('Search all regions').click()
 assert page.input_value('#query')=='Surrey' and page.input_value('#province')==''
 assert page.locator('#results h2').all_inner_texts()==['South'] and 'Surrey' not in page.url
 page.fill('#query','Langley')
 page.press('#query','ArrowDown')
 assert page.evaluate('document.activeElement.textContent')=='Langley, BC'
 page.keyboard.press('Escape')
 assert page.is_hidden('#place-options') and page.evaluate('document.activeElement.id')=='query'
 page.press('#query','ArrowDown')
 page.keyboard.press('Enter')
 assert page.input_value('#community')=='bc-langley'
 page.click('#reset')
 page.click('#filter-panel > summary')
 page.select_option('#contact','phone')
 page.click('#filter-panel > summary')
 page.click('#applied-filters button')
 assert page.input_value('#contact')=='' and page.is_hidden('#applied-filters')
 for label in ('Langley, BC', 'langley b.c.', 'Langley British Columbia'):
  page.fill('#query',label)
  assert page.locator('#results h2').all_inner_texts()==['East','West']
  assert '2 matching facilities in Langley, BC' in page.inner_text('#status')
  assert 'Langley' not in page.url
  assert page.locator('#place-options button').count()==1
  page.wait_for_selector('#school-link a')
  assert page.locator('#school-link a').get_attribute('href')=='https://coolcode.ca/schoolcompass/?province=BC&community=Langley'
  assert page.locator('#guide-link a').get_attribute('href')=='./records/bc-langley/'
 reveal_location(page);page.select_option('#age','under36')
 assert page.locator('#results h2').all_inner_texts()==['East']
 reveal_location(page);page.select_option('#age','')
 page.fill('#query','v3a4g4')
 assert 'mailing addresses' in page.inner_text('#postal-options')
 assert 'v3a' not in page.url.lower()
 page.get_by_role('button',name='Search postal area V3A').click()
 assert page.input_value('#query')=='V3A'
 assert 'East' in page.inner_text('#results') and 'West' in page.inner_text('#results')
 page.get_by_role('button',name='Search by community instead').click()
 assert page.input_value('#query')=='' and page.is_hidden('#postal-options')
 page.fill('#query','1 Langley Street')
 assert page.is_hidden('#place-options') and 'Langley' not in page.url
 page.fill('#query','langley')
 assert page.locator('#results h2').count()==4
 assert page.locator('#place-options button').count()==2
 page.press('#query','Enter')
 assert page.inner_text('#exact-options button')=='Only Langley, BC · 2'
 page.click('#exact-options button')
 assert page.is_hidden('#exact-options')
 assert page.input_value('#query')=='' and page.input_value('#community')=='bc-langley'
 assert page.locator('#results h2').all_inner_texts()==['East','West']
 assert '2025' in page.inner_text('#opening-summary')
 assert 'community=Langley' in page.url
 assert page.locator('#guide-link a').get_attribute('href')=='./records/bc-langley/'
 assert page.locator('#fee-link a').get_attribute('href')=='./bc-child-care-funding/?region=Fraser+Valley'
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 page.click('#fee-link a')
 page.wait_for_selector('#lab')
 assert page.input_value('#region')=='Fraser Valley'
 page.goto(base+'?province=BC&community=Langley')
 page.locator('.card').first.wait_for()
 reveal_location(page);page.select_option('#age','under36')
 assert '2025' in page.inner_text('#age-explanation')
 page.click('[data-shortlist="bc-east"]')
 page.fill('.card textarea','private note')
 page.get_by_text('Save or reopen a directory capture',exact=True).click()
 def load_capture(data):
  page.locator('#open-capture').set_input_files({'name':'directory.json','mimeType':'application/json','buffer':json.dumps(data).encode()})
 duplicate=dict(sample,facilities=sample['facilities'][:3]+[sample['facilities'][0]])
 load_capture(duplicate)
 page.wait_for_function("document.querySelector('#capture-feedback').textContent.includes('more than once')")
 assert page.is_hidden('#archive') and page.input_value('.card textarea')=='private note'
 load_capture(fixture_capture(dict(sample,facilities=sample['facilities'][2:])))
 page.wait_for_selector('#archive')
 assert not page.locator('#results h2 a, #examples button').count()
 assert page.is_hidden('#guide-link') and page.is_hidden('#school-link') and page.is_hidden('#fee-link')
 page.click('#restore-directory')
 assert page.is_hidden('#archive') and page.locator('#coverage-count').inner_text().startswith('4 listings')
 page.fill('#query','Fort Langley')
 page.locator('#place-options button').first.click()
 assert page.locator('#results h2').all_inner_texts()==['North']
 page.reload()
 page.wait_for_selector('#results h2')
 assert page.locator('#results h2').all_inner_texts()==['North']
 for town in ('Fort+Langley','fort+langley','FORT+LANGLEY'):
  page.goto(base+'?province=BC&community='+town)
  page.wait_for_selector('#results h2')
  assert page.input_value('#community')=='bc-fort-langley'
  assert page.locator('#results h2').all_inner_texts()==['North']
 page.fill('#query', 'Langley BC')
 assert 'outside the selected location' in page.inner_text('#results')
 assert page.is_hidden('#school-link') and page.is_hidden('#guide-link')
 page.goto(base+'?province=BC&community=Langley+-+BC')
 page.wait_for_selector('#results h2')
 assert page.input_value('#community')=='bc-langley'
 for query in ('Fort+Lang','Langley%2C+ON','Langley&community=Fort+Langley','Fort+Langley&province=ON'):
  page.goto(base+'?province=BC&community='+query)
  warning=page.get_by_text('Results cover a wider area',exact=False)
  warning.wait_for()
  assert not page.input_value('#community')
  reveal_location(page);page.select_option('#community','bc-langley')
  assert not warning.count()
 assert not errors,errors
 page.close()

def check_openings_and_stops(browser,base,current):
 from datetime import datetime,timezone
 page=browser.new_page(viewport={'width':320,'height':810})
 page.set_default_timeout(6000)
 page.route('**/assets/tool-metrics.js',lambda route:route.fulfill(status=200,body=''))
 page.route('**/schoolcompass/data/communities.json*',lambda route:route.fulfill(json=[]))
 errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 row=next(r for r in current['facilities'] if r['source']=='bc')
 doc=json.loads((ROOT/'web/data/boarding-stops.json').read_text())
 page.clock.set_fixed_time(datetime.fromisoformat(doc['through']+'T15:00:00').replace(tzinfo=timezone.utc))
 key,code,_,lat,lon=next(s for s in doc['stops'] if 49_000_000<s[3]<49_400_000 and -123_100_000<s[4]<-122_600_000)
 centre=dict(row,id='bc-east',postal='V3A 4G4',city='Langley',name='East',address='1 Field Street',type='Licensed Group',
             coordinates=[lon/10**6,lat/10**6],ages={'under36':True},vacancy=False,
             vacancy_updated='2025-01-01',vacancy_by_age={'under36':False})
 sample=fixture_capture(dict(current,facilities=[centre,dict(centre,id='bc-west',name='West',address='2 Field Street')]))
 page.route('**/data/latest.*.compact.gz', lambda route:route.fulfill(status=404))
 page.route('**/data/latest.json*',lambda route:route.fulfill(json=sample))
 board=dict(source=doc['source'],version=doc['version'],sha256=doc['sha256'],source_notice=doc['source_notice'],
            timezone='Etc/GMT+7',days=[doc['through']],routes={'99':'Test bus'},
            stops={key:[code,name,['99']] for key,code,name,*_ in doc['stops']})
 requests=[]
 def serve_board(route):
  requests.append((route.request.url,route.request.headers.get('referer')))
  route.fulfill(json=board)
 page.route('**/transitreceipt/data/world/translink/index.json*',serve_board)
 page.goto(base+'?province=BC&community=Langley')
 page.locator('[data-shortlist=bc-east]').click()
 page.locator('.card textarea').fill('Call at lunch')
 page.locator('[data-shortlist=bc-west]').click()
 assert not requests and page.locator('#change-count').is_hidden()
 centre.update(vacancy=True,vacancy_updated='2025-02-02',vacancy_by_age={'under36':True})
 page.reload()
 page.locator('#change-count').wait_for()
 assert '1 to review' in page.inner_text('#change-count')
 page.locator('#call-sheet > summary').click()
 page.select_option('#change-view','review')
 assert page.locator('#changes article:visible').count()==1
 change=page.locator('#changes article:visible')
 assert 'No opening marked' in change.inner_text() and 'Opening marked · Under 3 years' in change.inner_text()
 change.get_by_role('button',name='Mark reviewed').click()
 assert page.locator('#change-count').is_hidden()
 assert 'Same opening report' in page.inner_text('#changes')
 assert page.locator('.card textarea').first.input_value()=='Call at lunch'
 panel=page.locator('#sheet-bc-east .nearby')
 panel.locator('summary').click()
 link=panel.locator('a[href$="stop='+code+'"]')
 link.wait_for()
 assert 'Straight-line' in panel.inner_text() and doc['source_notice'] in panel.inner_text()
 assert link.get_attribute('href')=='/transitreceipt/?agency=translink&line=99&stop='+code
 assert link.get_attribute('referrerpolicy')=='no-referrer'
 assert len(requests)==1 and requests[0][0].endswith('/transitreceipt/data/world/translink/index.json') and not requests[0][1]
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 board['version']='stale'
 page.reload()
 page.locator('.card').first.wait_for()
 assert page.locator('#change-count').is_hidden()
 page.locator('.card .nearby summary').first.click()
 card=page.locator('.card .nearby').first
 card.get_by_text('could not be verified',exact=False).wait_for()
 assert card.locator('a[href*="stop="]').count()==0
 assert not errors,errors
 page.close()

def check_inspections(browser,base,current):
 page=browser.new_page(viewport={'width':320,'height':810})
 page.route('**/assets/tool-metrics.js',lambda route:route.fulfill(status=200,body=''))
 errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 edition=next(s['inspections'] for s in current['sources'] if s['id']=='ab')
 row=next(r for r in current['facilities'] if r.get('ab_prior') and r['capacity'] and
          r['ab_prior']!=r['capacity'] and any(e[2] and e[0]>edition['baseline'] for e in r['ab_history']))
 page.goto(base+'?province=AB')
 page.locator('.card').first.wait_for()
 page.locator('#query').fill(row['name'])
 button=page.locator('[data-shortlist="'+row['id']+'"]')
 card=page.locator('.card').filter(has=button)
 card.locator('.inspection-panel summary').click()
 assert card.locator('.inspection-date').count()==len({e[0] for e in row['ab_history'] if e[0]})
 assert 'Alberta child care lookup' in card.inner_text()
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 button.click()
 page.reload()
 page.locator('#call-sheet > summary').click()
 changes=page.locator('#changes')
 changes.wait_for()
 assert 'Licensed places changed from '+str(row['ab_prior'])+' to '+str(row['capacity']) in changes.inner_text()
 assert 'with findings' in changes.inner_text() and 'Last source check' in changes.inner_text()
 assert 'Same Alberta edition as saved' in changes.inner_text() and page.locator('#change-count').is_hidden()
 assert row['id'] not in page.url
 changes.locator('button').click()
 panel=page.locator('#sheet-'+row['id']+' .inspection-panel')
 assert panel.evaluate('node=>node.open')
 assert next(e[2] for e in row['ab_history'] if e[2]) in panel.inner_text()
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 page.emulate_media(media='print')
 assert changes.is_hidden() and panel.is_hidden()
 assert not errors,errors
 page.close()

def check_age_results(browser,base):
 page=browser.new_page(viewport={'width':320,'height':820})
 page.route('**/assets/tool-metrics.js',lambda route:route.fulfill(status=200,body=''))
 sample=json.loads((ROOT/'web/data/latest.json').read_text())
 row=next(r for r in sample['facilities'] if r['province']=='BC')
 common=dict(row,city='Langley',vacancy=True,vacancy_updated='2026-02-12',vacancy_by_age={'under36':True},
             phone='604-555-0111',ages={'under36':True})
 sample['facilities']=[
  dict(common,id='bc-listed',name='Listed'),
  dict(common,id='bc-ask',name='Unsure',ages={'under36':None}),
  dict(common,id='bc-missing',name='Missing',ages={},phone=''),
  dict(common,id='bc-other',name='Other',ages={'under36':False}),
  dict(common,id='bc-different',name='Different',vacancy_by_age={'preschool':True}),
  dict(common,id='bc-elsewhere',name='Elsewhere',city='Fort Langley')]
 page.route('**/data/latest.*.compact.gz', lambda route:route.fulfill(status=404))
 page.route('**/data/latest.json*',lambda route:route.fulfill(json=fixture_capture(sample)))
 page.route('**/schoolcompass/data/communities.json', lambda route:route.fulfill(json=[['BC','Langley']]))
 page.goto(base+'?province=BC&community=Fort+Langley')
 page.wait_for_selector('#results h2')
 assert page.locator('#results h2').all_inner_texts()==['Elsewhere']
 assert page.locator('#school-link').is_hidden()
 page.goto(base+'?province=BC&community=Langley&age=under36')
 page.wait_for_selector('#school-link a')
 assert page.locator('#school-link a').get_attribute('href')=='https://coolcode.ca/schoolcompass/?province=BC&community=Langley'
 assert page.locator('#school-link a').get_attribute('referrerpolicy')=='no-referrer'
 page.wait_for_selector('#age-ask')
 assert page.inner_text('#age-listed strong')=='2' and page.inner_text('#age-ask strong')=='2'
 assert page.locator('#results h2').all_inner_texts()==['Different','Listed']
 assert page.locator('#results .opening-group').first.inner_text()=='Check which ages the opening covers'
 page.click('#age-openings')
 assert page.locator('#results h2').all_inner_texts()==['Listed']
 assert 'ageView=openings' in page.url
 page.reload()
 page.wait_for_selector('#age-openings[aria-pressed=true]')
 assert page.locator('#results h2').all_inner_texts()==['Listed']
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 page.press('#age-ask','Enter')
 assert page.locator('#results h2').all_inner_texts()==['Missing','Unsure']
 assert page.locator('.age-question').count()==2
 page.click('#quick-phone')
 assert page.locator('#results h2').all_inner_texts()==['Unsure']
 assert 'ageView=ask' in page.url and 'contact=phone' in page.url
 page.set_viewport_size({'width':1280,'height':840})
 page.reload()
 page.wait_for_selector('#age-ask[aria-pressed=true]')
 page.click('[data-shortlist="bc-ask"]')
 page.check('#saved-only')
 page.click('#call-sheet summary')
 assert 'Ask about this age' in page.inner_text('#sheet-bc-ask')
 assert 'bc-ask' not in page.url and 'saved' not in page.url
 page.click('#age-listed')
 assert page.locator('#results article').count()==0
 assert 'Try Providers to ask' in page.inner_text('#age-explanation')
 assert 'ageView' not in page.url
 assert 'age unconfirmed' in page.inner_text('#see-results')
 page.click('#see-results')
 assert 'ageView=ask' in page.url
 assert page.locator('#results h2').all_inner_texts()==['Unsure']
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 page.click('#reset')
 assert page.is_hidden('#age-results') and 'ageView' not in page.url
 page.close()

def check_call_plan(browser,base):
 page=browser.new_page(viewport={'width':320,'height':820})
 page.route('**/assets/tool-metrics.js',lambda route:route.fulfill(status=200,body=''))
 sample=json.loads((ROOT/'web/data/latest.json').read_text())
 row=next(r for r in sample['facilities'] if r['province']=='BC')
 sample['facilities']=[
  dict(row,id='bc-alpha',name='Alpha',city='Langley',ages={'preschool':None},phone='604-555-0111',vacancy=None),
  dict(row,id='bc-beta',name='Beta',city='Langley',ages={'preschool':True},phone='1 604 555 0111',vacancy=True,vacancy_updated='2025-01-01'),
  dict(row,id='bc-gamma',name='Gamma',city='Langley',ages={'preschool':False},phone='604-555-0113')]
 page.route('**/data/latest.*.compact.gz', lambda route:route.fulfill(status=404))
 page.route('**/data/latest.json*',lambda route:route.fulfill(json=fixture_capture(sample)))
 page.goto(base+'?province=BC&community=Langley')
 page.locator('.card').first.wait_for()
 requests=[]
 page.on('request',lambda req: requests.append(req.url))
 for key in ('alpha','beta','gamma'):
  page.locator(f'[data-shortlist="bc-{key}"]').click()
 page.locator('#call-sheet summary').click()
 page.click('#compare-toggle')
 assert page.locator('#compare-pair table').is_visible()
 picks=page.locator('#compare-pair select')
 picks.first.select_option('bc-gamma')
 picks.last.select_option('bc-gamma')
 assert picks.first.input_value()!='bc-gamma' and picks.last.input_value()=='bc-gamma'
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 page.select_option('#sheet-age','preschool')
 assert page.locator('#compare-pair select').last.input_value()=='bc-gamma'
 # A comparison opened from a third listing must include the requested provider.
 selected=picks.evaluate_all('els=>els.map(s=>s.value)')
 third=next(key for key in ('bc-alpha','bc-beta','bc-gamma') if key not in selected)
 page.locator(f'[data-shortlist="{third}"] + button').click()
 assert picks.last.input_value()==third and page.is_visible('#compare-pair')
 page.locator('#compare-pair tfoot button').last.click()
 assert page.evaluate('document.activeElement.id')=='sheet-'+third
 page.locator('#sheet-'+third+' .back-to-compare').click()
 assert page.evaluate('document.activeElement.id')=='compare-toggle'
 page.wait_for_selector('#sheet-bc-beta')
 assert page.locator('#sheet-list section h3').all_text_contents()==['Beta','Alpha','Gamma']
 assert '2 distinct numbers' in page.inner_text('#sheet-status')
 assert page.locator('#sheet-list a[href^="tel:"]').count()==2
 assert 'Ask about this age' in page.inner_text('#sheet-bc-alpha')
 page.select_option('#sheet-bc-alpha select','No space')
 page.select_option('#sheet-bc-beta select','Opening confirmed')
 page.select_option('#sheet-bc-gamma select','Check again')
 page.fill('#sheet-bc-alpha input','2027-04-19')
 page.fill('#sheet-bc-beta input','2027-02-01')
 page.locator('#callback-list button').first.click()
 assert page.evaluate('document.activeElement.id')=='sheet-bc-beta'
 page.locator('.card textarea').first.fill('Private text')
 assert 'Private text' not in page.inner_text('#comparison')
 dialogs=[]
 def decline(dialog):
  dialogs.append(dialog.message)
  dialog.dismiss()
 page.once('dialog',decline)
 page.locator('[data-shortlist]').first.click()
 assert len(dialogs)==1 and page.locator('.card textarea').first.input_value()=='Private text'
 page.click('#draft-toggle')
 page.fill('#start-month','2027-09')
 assert 'September 2027' in page.inner_text('#draft-text')
 assert 'Private text' not in page.inner_text('#draft-text')
 assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
 assert not requests, requests
 assert '2027' not in page.url and 'preschool' not in page.url
 page.evaluate('window.print=()=>{}')
 page.click('#print-sheet')
 page.emulate_media(media='print')
 assert page.locator('#sheet-list .private:visible').count()==0
 assert page.is_hidden('#draft') and page.is_hidden('#callbacks') and page.is_hidden('#comparison')
 assert '2027-04-19' not in page.inner_text('body')
 page.emulate_media(media='screen')
 page.set_viewport_size({'width':1280,'height':900})
 page.reload()
 page.locator('.card').first.wait_for()
 if not page.locator('#call-sheet').evaluate('node=>node.open'):
  page.locator('#call-sheet summary').click()
 page.wait_for_selector('#sheet-bc-beta')
 assert page.input_value('#sheet-bc-beta select')=='Opening confirmed'
 assert page.input_value('#sheet-bc-alpha select')=='No space'
 assert page.input_value('#sheet-bc-gamma select')=='Check again'
 assert page.input_value('#sheet-bc-alpha input')=='2027-04-19'
 assert 'Private text' in page.locator('.card textarea').first.input_value()
 assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
 page.close()

def check_contacts(page,base):
 page.goto(base+'records/')
 page.fill('#guide-query','halifax')
 page.locator('#guide-matches a[href="ns-halifax/"]').click()
 assert page.url.endswith('/records/ns-halifax/')
 page.fill('#guide-query','no-matches-should-exist-111')
 assert 'No matches' in page.inner_text('#guide-hits')
 first=page.locator('#providers .provider-list li span').first.evaluate('el=>el.firstChild.textContent')
 page.fill('#guide-query',first)
 assert first in page.inner_text('#guide-matches')
 assert first not in page.url
 provider=page.locator('#guide-matches .provider-link').first
 assert provider.get_attribute('href').startswith('../../?provider=')
 assert provider.get_attribute('href').endswith('#status')
 page.fill('#guide-query','')
 assert not page.locator('#guide-matches li').count()
 page.goto(base+'?province=AB&community=Fort+Saskatchewan')
 page.wait_for_selector('#results .card')
 assert page.input_value('#community')=='ab-fort-saskatchewan'
 assert page.locator('#place-panel').evaluate('p=>p.open')
 for province,city,contact,scheme in [('ON','toronto','phone','tel:'),('MB','winnipeg','email','mailto:')]:
  page.goto(base+'records/'+province.lower()+'-'+city+'/')
  assert page.locator('#providers a[href^="'+scheme+'"]').count()>0
  if province=='ON':
   assert 'Don’t add the two limits' in page.inner_text('#providers')
  page.locator('#providers a[href*="contact='+contact+'"]').first.click()
  card=page.locator('.card').first
  card.wait_for()
  assert page.input_value('#contact')==contact
  assert card.locator('a[href^="'+scheme+'"]').count()>0
  if province=='ON':
   assert 'Ontario finder · checked' in card.inner_text()
   assert 'matching numbers' in page.inner_text('#scope-note')
  else:
   page.select_option('#contact','phone')
   assert 'contact=phone' in page.url
   assert page.locator('.card').first.locator('a[href^="tel:"]').count()>0
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
  page.click('#reset')
  assert page.input_value('#contact')==''

def check_funding(page,base):
 page.goto(base+'records/bc-surrey/')
 page.locator('a[href*="bc-child-care-funding"]').first.click()
 page.wait_for_selector('#lab')
 assert page.input_value('#region')=='Metro'
 assert page.inner_text('#total')=='$22,176'
 page.click('[data-demo="Fraser Valley"]')
 assert page.inner_text('#public')=='$10,800'
 assert page.inner_text('#parents')=='$8,244'
 page.click('[data-demo=floor]')
 assert page.inner_text('#public')=='$750'
 assert page.inner_text('#parents')=='$200'
 page.fill('#fee','199')
 assert page.is_hidden('#result')
 page.select_option('#kind','Family')
 page.select_option('#age','2')
 page.locator('#chart button').filter(has_text='Northern').click()
 assert page.inner_text('#parents')=='$400'
 assert page.inner_text('#public')=='$500'
 page.fill('#count','1.2')
 assert page.is_hidden('#result')
 page.fill('#count','2')
 assert page.inner_text('#total')=='$1,800'
 page.click('#evidence summary')
 assert page.locator('tbody tr').count()==36
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')

def check_alberta_archive(browser,base):
 for width in [320,1280]:
  page=browser.new_page(viewport={'width':width,'height':850})
  errors=[]
  page.on('pageerror',lambda error:errors.append(str(error)))
  page.goto(base+'alberta-history/')
  page.locator('#stats strong').first.wait_for()
  assert '3,087' in page.inner_text('#stats')
  assert '14,083' in page.inner_text('#limits')
  assert page.locator('#bars button:disabled').count()==3
  assert page.locator('#subset option').count()==2
  assert page.locator('#pair option').count()==38
  assert '10,181 of 12,546' in page.inner_text('#matched')
  assert '29 had a change' in page.inner_text('#revisions')
  page.select_option('#pair','2015-12')
  assert '9,245 of 11,526' in page.inner_text('#matched')
  with page.expect_download() as exported:
   page.click('#save-overlaps')
  assert len(exported.value.path().read_text().splitlines())==39
  page.click('#pair-sources a:last-child')
  page.wait_for_selector('#pair option',state='attached')
  assert page.input_value('#pair')=='2015-12'
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
  page.select_option('#month',value='41')
  page.select_option('#city',value='CALGARY')
  page.select_option('#subset',value='changed')
  assert page.locator('#results button').count()
  page.goto(base+'alberta-history/?period=1#listing=a88e160202bdfbcf')
  page.locator('#profile .days details').first.wait_for()
  assert page.locator('#profile .days details').count()==23
  assert page.locator('#profile table').is_hidden()
  page.get_by_text('Licensed places by edition',exact=True).click()
  assert page.locator('#profile table').is_visible()
  page.check('#profile input')
  assert page.locator('#profile .days details').count()==7
  page.locator('#profile .days summary').first.click()
  assert page.locator('#profile .days .version:visible').count()>=2
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
  page.select_option('#era',value='0')
  page.locator('#bars button').first.wait_for()
  assert page.locator('#bars button').count()==22 and page.is_hidden('#profile')
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
  page.fill('#query','<invalid>')
  assert page.locator('#results button').count()==0
  assert not errors, errors
  page.close()

def check_shift_chart(browser,base,current):
 source=next((s for s in current['sources'] if s['id']=='on'),None)
 if not source or not source.get('resource_url') or not source.get('coverage_date'):return
 rows=[r for r in current['facilities'] if r['source']=='on']
 page=browser.new_page(viewport={'width':320,'height':640})
 page.route('**/assets/tool-metrics.js',lambda route:route.fulfill(status=200,body=''))
 errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(base+'?shift=weekend')
 page.wait_for_selector('#browse-regions:not([disabled])')
 assert page.locator('#shift-card').is_visible()
 assert page.locator('[data-shift=weekend]').get_attribute('aria-pressed')=='true'
 assert page.locator('#shift-card details a').first.get_attribute('href')==source['resource_url']
 for width,hours in ((320,'weekend'),(390,'both'),(1280,'overnight')):
  page.set_viewport_size({'width':width,'height':820})
  page.click(f'[data-shift={hours}]')
  assert 'shift='+hours in page.url
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
  assert page.locator('#query').bounding_box()['y'] < 350
  chart=page.locator(f'[data-view={hours}]')
  # Keep the action next to the field on all screens. The optional Ontario
  # chart follows the controls on phones and remains visible on arrival.
  query=page.locator('#query').bounding_box()
  action=page.locator('#browse-regions').bounding_box()
  heading=chart.locator('h2').bounding_box()
  assert action['y'] <= query['y'] + query['height'] + 15
  if width < 600:
   assert query['y'] < action['y'] < heading['y']
  assert heading['y']+heading['height'] < 820, (width,heading)
  terms=('overnight','weekend') if hours=='both' else (hours,)
  matching=[r for r in rows if all(r['operating'].get(k) is True for k in terms)]
  assert page.inner_text(f'[data-shift={hours}] strong')==f'{len(matching):,}'
  overnight=sum(r['operating'].get('overnight') is True for r in rows)
  prefix=f'{len(matching):,} of {overnight:,} overnight' if hours=='both' and overnight>1 else f'{len(matching):,} licence'
  assert chart.locator('h2').inner_text().startswith(prefix)
  for i,(slug,kind) in enumerate((('agency','Home child care agency (office)'),('centre','Child Care Centre'))):
   subset=[r for r in matching if r['type']==kind]
   assert chart.locator('.shift-row strong').nth(i).inner_text()==f'{len(subset):,}'
   if not subset:
    assert chart.locator(f'[data-kind={slug}]').count()==0
    continue
   chart.locator(f'[data-kind={slug}]').click()
   assert page.locator('#shift-card').is_hidden()
   assert page.input_value('#licence')==slug and page.input_value('#province')=='ON'
   assert page.input_value('#hours')==hours and f'licence={slug}' in page.url
   assert page.inner_text('#status').startswith(f'{len(subset):,} {slug} licence')
   assert page.evaluate('document.activeElement.id')=='status'
   while page.locator('#more').is_visible():page.click('#more')
   notes=page.locator('.licence-note').all_inner_texts()
   assert all(all(k in note for k in terms) and source['coverage_date'] in note for note in notes)
   assert sorted(note.split()[1] for note in notes)==sorted(r['id'][3:] for r in subset)
   assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
   page.click('#shift-return')
   assert page.input_value('#province')=='' and chart.is_visible()
  if matching:
   chart.locator('.shift-all').click()
   assert page.input_value('#licence')==''
   assert page.inner_text('#status').startswith(f'{len(matching):,} licence')
   page.click('#shift-return')
 page.goto(base+'?province=ON&hours=both#status')
 page.wait_for_function("document.querySelector('#status').textContent.includes('licence')")
 assert page.input_value('#hours')=='both'
 assert 'listing overnight and weekend care' in page.inner_text('#status')
 page.goto(base+'?province=ON&hours=overnight&licence=centre#status')
 page.wait_for_function("document.querySelector('#status').textContent.includes('licence')")
 assert page.input_value('#licence')=='centre'
 reveal_location(page);page.select_option('#province','NS')
 assert not page.input_value('#licence') and page.is_hidden('#licence-field')
 assert 'licence=' not in page.url
 page.click('#reset')
 page.fill('#query','private input')
 assert page.is_hidden('#shift-card') and 'private' not in page.url
 assert not errors,errors
 page.close()


def main():
 screenshots=ROOT/'browser-checks';screenshots.mkdir(exist_ok=True)
 with tempfile.TemporaryDirectory() as temp:
  shutil.copytree(ROOT/'dist',Path(temp)/ROOT.name)
  server=ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=temp));threading.Thread(target=server.serve_forever,daemon=True).start()
  try:
   with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1280,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.route('**/assets/tool-metrics.js',lambda route:route.fulfill(status=200,body=''))
    page.route('https://tile.openstreetmap.org/**',lambda route:route.abort())
    page.goto(f'http://127.0.0.1:{server.server_port}/{ROOT.name}/')
    page.wait_for_function("document.querySelector('#status').textContent.includes('Search a community')")
    assert page.locator('.card').count()==0 and page.locator('#show-map').is_hidden()
    if page.locator('#scope-note .region-alert').count():
     assert page.locator('#scope-note .region-alert').first.is_hidden()
     page.click('#scope-note summary')
     assert page.locator('#scope-note .region-alert').first.is_visible()
    reveal_location(page);page.locator('#province').select_option('BC')
    assert page.locator('.card').count()==0 and 'provincial funding' in page.locator('#scope-note').inner_text()
    page.locator('#browse-province').click()
    assert page.locator('.card').count()>0 and 'province=BC' in page.url
    page.locator('#reset').click()
    page.set_viewport_size({'width':320,'height':800})
    assert page.locator('link[rel=icon]').get_attribute('href').endswith('care-pin.svg')
    page.locator('#query').fill('Halifax')
    page.locator('#query').press('Enter')
    assert page.evaluate('document.activeElement.id') == 'status'
    assert page.locator('#see-results').is_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.locator('#see-results').click()
    assert page.evaluate('document.activeElement.id') == 'status'
    page.screenshot(path=str(screenshots/'mobile-results.png'))
    page.set_viewport_size({'width':1280,'height':1000})
    page.locator('.card').first.get_by_role('button',name='Add to shortlist',exact=True).click()
    assert page.locator('#saved-count').inner_text() == '1'
    assert page.evaluate("document.activeElement.hasAttribute('data-shortlist')")
    page.locator('.card').first.locator('textarea').fill('<img src=x onerror=alert(1)> Call Tuesday')
    # Reload while the note still has focus. An edit must survive without a blur event.
    page.reload();page.wait_for_function("!document.querySelector('#status').textContent.startsWith('Loading')");page.locator('#saved-only').check()
    assert page.locator('.card').count()==1
    assert 'Call Tuesday' in page.locator('textarea').input_value()
    assert page.locator('#results img').count()==0
    page.locator('.plan select').first.select_option('Waitlisted')
    page.locator('#query').fill('no-such-provider-x')
    assert page.locator('.card').count()==0
    page.locator('#call-sheet summary').click()
    page.locator('#sheet-list section').wait_for()
    assert 'Waitlisted' in page.inner_text('#sheet-list')
    assert 'Call Tuesday' not in page.inner_text('#call-sheet')
    page.set_viewport_size({'width':320,'height':810})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.evaluate('window.print=()=>{}')
    page.locator('#print-sheet').click()
    page.emulate_media(media='print')
    assert page.locator('#sheet-list .write-in').first.is_visible()
    assert not page.locator('#results').is_visible()
    page.emulate_media(media='screen')
    page.evaluate("window.dispatchEvent(new Event('afterprint'))")
    page.locator('#call-sheet summary').click()
    page.locator('#query').fill('')
    page.set_viewport_size({'width':1280,'height':1000})
    with page.expect_download() as download:page.locator('#export').click()
    assert download.value.suggested_filename=='carecompass-shortlist.csv'
    page.locator('#reset').click();reveal_location(page);page.locator('#province').select_option('BC');page.locator('#query').fill('Surrey')
    assert page.locator('.card').count()>0
    page.locator('#quick-phone').click()
    assert page.input_value('#contact')=='phone' and 'contact=phone' in page.url
    assert 'Surrey' not in page.url
    page.locator('#quick-phone').click()
    assert page.input_value('#contact')==''
    page.locator('#show-map').click();assert page.locator('#map').is_visible()
    page.locator('#tile-warning').wait_for()
    page.locator('#show-map').click()
    page.set_viewport_size({'width':390,'height':844})
    # A shared point must keep all providers, including one without a phone.
    sample=json.loads((ROOT/'web/data/latest.json').read_text())
    row=next(r for r in sample['facilities'] if r['province']=='BC' and r.get('coordinates'))
    sample['facilities']=[dict(row,id='bc-one',name='Surrey Alpha',phone='6045550112 ext 4'),
                          dict(row,id='bc-two',name='Surrey Beta',phone=''),
                          dict(row,id='bc-three',name='Surrey Gamma',location_withheld=True)]
    page.locator('#open-capture').set_input_files({'name':'shared.json','mimeType':'application/json','buffer':json.dumps(fixture_capture(sample)).encode()})
    page.wait_for_function("document.querySelector('#map-status').textContent.includes('2 of 3 listings')")
    page.locator('.card').nth(1).get_by_role('button',name='Show on map').click()
    popup=page.locator('.map-contacts')
    assert '2 listings at this point' in popup.inner_text()
    assert 'Beta' in popup.locator(':scope > div > strong').first.inner_text()
    assert 'Phone not supplied' in popup.inner_text()
    assert popup.locator('a[href^="tel:"]').get_attribute('href')=='tel:+16045550112;ext=4'
    assert 'Gamma' not in popup.inner_text()
    assert page.locator('#map path.leaflet-interactive').count()==1
    page.locator('#query').fill('Gamma')
    assert page.locator('#map-panel').is_hidden() and 'No map points' in page.locator('#map-status').inner_text()
    page.locator('#query').fill('Surrey')
    sample['facilities']=[dict(row,id='mb-four',province='MB',source='mb',name='Placeholder',coordinates=[-98.813876,53.760861])]
    page.locator('#reset').click()
    page.locator('#open-capture').set_input_files({'name':'placeholder.json','mimeType':'application/json','buffer':json.dumps(fixture_capture(sample)).encode()})
    page.locator('#query').fill('Placeholder')
    page.get_by_text('Map omitted.',exact=False).wait_for()
    assert page.locator('#show-map').is_hidden()
    page.set_viewport_size({'width':1280,'height':1000})
    previous=json.loads((ROOT/'web/data/latest.json').read_text());previous['facilities']=previous['facilities'][:1];previous['checked_at']='2025-01-01T00:00:00Z'
    # Reopen a pre-inspection export without partial modern source metadata.
    previous['facilities'][0].pop('ab_history',None)
    previous['facilities'][0].pop('ab_prior',None)
    for source in previous['sources']: source.pop('inspections',None)
    page.locator('#open-capture').set_input_files({'name':'earlier.json','mimeType':'application/json','buffer':json.dumps(fixture_capture(previous)).encode()})
    page.wait_for_function("document.querySelector('#storage-status').textContent.includes('2025-01-01')")
    page.locator('#reset').click()
    assert page.locator('.card').count()==0
    reveal_location(page);page.locator('#province').select_option(previous['facilities'][0]['province']);page.locator('#browse-province').click()
    assert page.locator('.card').count()==1
    assert page.locator('#language-field').is_hidden()
    assert page.locator('#province option').count() == 2
    assert page.locator('#province option').last.get_attribute('value') == previous['facilities'][0]['province']
    page.locator('#source-dates > summary').click()
    assert page.locator('#sources').is_visible()
    assert '2025-01-01' in page.locator('#sources').inner_text()
    page.route('**/data/latest.*.compact.gz', lambda route:route.fulfill(status=404))
    page.route('**/data/latest.json*',lambda route:route.fulfill(status=503,body='temporarily unavailable'))
    page.reload();page.wait_for_function("document.querySelector('#status').textContent.includes('could not load')")
    page.unroute('**/data/latest.json*');page.reload()
    page.wait_for_function("document.querySelector('#status').textContent.includes('matching facilities')")
    page.locator('#reset').click()
    page.wait_for_function("document.querySelector('#status').textContent.includes('Search a community')")
    page.screenshot(path=str(screenshots/'desktop.png'),full_page=True)
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.screenshot(path=str(screenshots/'mobile.png'),full_page=True)
    base=f'http://127.0.0.1:{server.server_port}/{ROOT.name}/'
    page.goto(base+'records/ns-halifax/')
    page.get_by_role('link',name='Build a Halifax contact shortlist').click()
    page.locator('.card').first.wait_for()
    assert page.locator('#community').input_value()=='ns-halifax' and page.locator('#province').input_value()=='NS'
    current=json.loads((ROOT/'web/data/latest.json').read_text())
    expected=sum(local_key(r['city'])=='halifax' and r['province']=='NS' for r in current['facilities'])
    assert page.locator('#status').inner_text().startswith(f'{expected:,} matching')
    correct=sum(r['ages'].get('infant') is True for r in current['facilities'] if r['province']=='NS' and local_key(r['city'])=='halifax')
    if correct:
     page.locator('#filter-panel summary').click()
     reveal_location(page);page.locator('#age').select_option('infant')
     assert page.locator('#status').inner_text().startswith(f'{correct:,} matching')
     page.reload();page.locator('.card').first.wait_for()
     assert page.locator('#age').input_value()=='infant' and page.locator('#community').input_value()=='ns-halifax'
    else:
     assert page.locator('#age-coverage').is_visible()
    reveal_location(page);page.locator('#province').select_option('BC')
    assert page.locator('#community').input_value()=='' and 'community=' not in page.url
    bc = [r for r in current['facilities'] if r['province']=='BC']
    supplied = sum(any(v is True for v in r["ages"].values()) for r in bc)
    if supplied<len(bc):
     assert page.locator('#age-supplied').is_visible()
     assert f'BC · {supplied:,} of {len(bc):,}' in page.inner_text('#age-supplied')
    nb = [r for r in current['facilities'] if r['province']=='NB']
    if nb:
     page.goto(base+'?province=NB'); page.locator('.card').first.wait_for()
     assert page.locator('#status').inner_text().startswith(f'{len(nb):,} matching')
     assert page.locator('#hours').is_disabled() and page.locator('#program').is_disabled()
     assert page.locator('#age option[value="toddler"]').evaluate("option => option.disabled && option.hidden")
     page.get_by_role('button',name='Add to shortlist',exact=True).first.click()
     page.reload(); page.locator('.card').first.wait_for(); page.locator('#saved-only').check()
     assert page.locator('.card').count()==1 and page.locator('#province').input_value()=='NB'
     french=sum(r.get('languages') in ('French','Bilingual') for r in nb)
     if french:
      page.goto(base+'?province=NB&language=french'); page.locator('.card').first.wait_for()
      assert page.locator('#language').input_value()=='french'
      assert page.locator('#status').inner_text().startswith(f'{french:,} matching')
      reveal_location(page);page.locator('#province').select_option('BC')
      assert page.locator('#language-field').is_hidden() and 'language=' not in page.url
    if {r['province'] for r in current['facilities']} >= {'ON', 'QC', 'AB'}:
     page.goto(base);page.wait_for_function("document.querySelector('#status').textContent.includes('Search a community')")
     page.locator('#official-directory-list summary').click()
     assert page.locator('#official-directories a').count()==13
     page.locator('#filter-panel summary').click();page.locator('#language').select_option('french')
     count=sum(r['province'] in ('NB','ON','MB','PE','SK') and bool({v.strip().lower() for v in r['languages'].split(',')} & {'french','bilingual'}) for r in current['facilities'])
     assert page.locator('#status').inner_text().startswith(f'{count:,} matching')
     page.goto(base+'?province=QC&community=Montr%C3%A9al');page.locator('.card').first.wait_for()
     assert page.locator('#community').input_value()=='qc-montreal' and page.locator('#results .vacancy').count()==0
     page.locator('#reset').click();page.locator('#query').fill('Montreal');page.locator('.card').first.wait_for()
     assert page.locator('#results a[href^="tel:"]').count()>0
     on=next(r for r in current['facilities'] if r['province']=='ON' and 'agency' in r['type'].lower())
     page.goto(base+'?province=ON');page.locator('.card').first.wait_for();page.locator('#query').fill(on['name'])
     assert 'Agency office.' in page.locator('#results').inner_text()
     verify=browser.new_page(viewport={'width':320,'height':800})
     verify.route('**/assets/tool-metrics.js',lambda route:route.fulfill(status=200,body=''))
     verify.goto(base+'?province=ON&community=Toronto')
     centres=verify.locator('#results .card').filter(has_text='Directory details and licensed capacity')
     centres.first.wait_for()
     centres.first.locator('summary').first.click()
     assert 'Don’t add the two limits' in centres.first.inner_text()
     for i in range(2):
      card=centres.nth(i)
      assert card.get_by_role('link',name='Check phone and capacity').get_attribute('href')==ONTARIO_FINDER
      card.locator('[data-shortlist]').click()
     verify.locator('#call-sheet summary').click()
     verify.click('#compare-toggle')
     links=verify.locator('#compare-pair tbody a')
     assert links.count()==2 and links.first.get_attribute('href')==ONTARIO_FINDER
     assert 'noreferrer' in links.first.get_attribute('rel')
     assert 'Don’t add the two limits' in verify.inner_text('#compare-pair')
     assert verify.evaluate('document.documentElement.scrollWidth<=innerWidth')
     verify.close()
     ab=next(r for r in current['facilities'] if r['province']=='AB' and 'home' in r['type'].lower())
     page.goto(base+'?province=AB');page.locator('.card').first.wait_for();page.locator('#query').fill(ab['name'])
     assert 'may be an agency office' in page.locator('#results').inner_text()
     check_inspections(browser,base,current)
     check_openings_and_stops(browser,base,current)
    check_contacts(page,base)
    mb = [r for r in current['facilities'] if r['province'] == 'MB']
    if mb:
     page.goto(base+'?province=MB');page.locator('.card').first.wait_for()
     assert page.locator('#status').inner_text().startswith(f'{len(mb):,} matching')
     assert page.get_by_role('link',name='Official provider listing',exact=True).count() > 0
     source = next(s for s in current['sources'] if s['id'] == 'mb')
     if source.get('check_failed_at') == 'short_inventory':
      warning = page.inner_text('#scope-note')
      assert source['check_status'] == 'retained' and source['checked_at'][:10] in warning
      assert 'unusually short' in warning and source['last_attempt_at'][:10] in warning
      if 'finder_comparison' in source:
       overlap = f"{source['finder_comparison']['matched']:,} of the {source['record_count']:,} earlier"
       assert overlap in warning and 'does not mean the provider closed' in warning
      if source.get('finder_groups'):
       page.get_by_text('Compare earlier listings by type',exact=True).click()
       assert 'operating facility numbers' in page.inner_text('#scope-note')
     page.goto(base+'records/mb-winnipeg/')
     if 'finder_comparison' in source:
      assert 'Across Manitoba, ' + overlap in page.inner_text('body')
     page.get_by_role('link',name='Build a Winnipeg contact shortlist').click()
     page.locator('.card').first.wait_for()
     assert page.locator('#community').input_value() == 'mb-winnipeg'
     page.get_by_role('button',name='Add to shortlist',exact=True).first.click()
     page.reload();page.locator('.card').first.wait_for();page.locator('#saved-only').check()
     assert page.locator('.card').count() == 1
    nl = [r for r in current['facilities'] if r['province'] == 'NL']
    if nl:
     page.goto(base+'?province=NL');page.locator('.card').first.wait_for()
     assert page.locator('#status').inner_text().startswith(f'{len(nl):,} matching')
     assert 'named child-care centres' in page.locator('#scope-note').inner_text()
     assert page.locator('#hours').is_disabled() and page.locator('#program').is_disabled()
     assert page.locator('#age option[value="infant"]').evaluate('option => option.disabled && option.hidden')
     page.locator('#filter-panel summary').click();reveal_location(page);page.locator('#age').select_option('under36')
     count = sum(r['age_months']['minimum'] < 36 for r in nl)
     assert page.locator('#status').inner_text().startswith(f'{count:,} matching')
     assert 'exact age range' in page.locator('#age-coverage').inner_text()
     page.goto(base+'records/nl-st-john-s/')
     page.get_by_role('link',name="Build a St. John's contact shortlist").click()
     page.locator('.card').first.wait_for()
     assert page.locator('#community').input_value() == 'nl-st-john-s'
     assert page.locator('#province').input_value() == 'NL'
     page.get_by_role('button',name='Add to shortlist',exact=True).first.click()
     page.reload();page.locator('.card').first.wait_for();page.locator('#saved-only').check()
     assert page.locator('.card').count() == 1
     page.locator('.card details summary').first.click()
     assert 'Operating Grant Program:' in page.locator('.card').inner_text()
     assert page.get_by_role('link',name='Official provider listing',exact=True).count() == 1
     page.screenshot(path=str(screenshots/'newfoundland-shortlist.png'),full_page=True)
    for code, city, slug in [('YT','Whitehorse','whitehorse'), ('NT','Yellowknife','yellowknife'), ('NU','Iqaluit','iqaluit')]:
     territorial = [r for r in current['facilities'] if r['province'] == code]
     if not territorial: continue
     page.goto(base+'?province='+code);page.locator('.card').first.wait_for()
     assert page.locator('#status').inner_text().startswith(f'{len(territorial):,} matching')
     assert page.locator('#show-map').is_hidden()
     source = next(s for s in current['sources'] if s['id'] == code.lower())
     if source.get('check_status') == 'retained':
      assert 'latest source check could not complete' in page.locator('#scope-note').inner_text()
      assert page.locator('#scope-note a').get_attribute('href') == source['url']
      assert source['checked_at'][:10] in page.locator('#scope-note').inner_text()
      if source.get('independent_checked_at'): assert 'independent check' in page.locator('#scope-note').inner_text()
      if source.get('directory_comparison'):
       page.get_by_text('Check the new NWT directory counts',exact=True).click()
       assert 'distinct profile links' in page.locator('#scope-note').inner_text()
       assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
      if source.get('indexed_review_at'): assert 'Indexed copies' in page.locator('#scope-note').inner_text()
     assert 'Province or territory' in page.locator('label').filter(has=page.locator('#province')).inner_text()
     if code in ('NT','NU'): assert page.locator('#age').is_disabled()
     page.goto(base+'records/'+code.lower()+'-'+slug+'/')
     page.get_by_role('link', name='Build a '+city+' contact shortlist').click()
     page.locator('.card').first.wait_for()
     assert page.locator('#province').input_value() == code
     assert page.locator('#community').input_value() == code.lower()+'-'+slug
     count = sum(r['city'] == city for r in territorial)
     assert page.locator('#status').inner_text().startswith(f'{count:,} matching')
     if code == 'NU':
      assert '06-17-2026 (as printed)' in page.locator('.card').first.inner_text()
      assert page.locator('.card a[href^="tel:+1867"]').count() > 0
     assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
     page.screenshot(path=str(screenshots/(code.lower()+'-community.png')),full_page=True)
    for code, city in [('SK','Saskatoon'), ('PE','Charlottetown')]:
     rows = [r for r in current['facilities'] if r['province'] == code]
     if not rows: continue
     page.goto(base+'?province='+code);page.locator('.card').first.wait_for()
     assert page.locator('#status').inner_text().startswith(f'{len(rows):,} matching')
     assert page.locator('#show-map').is_hidden()
     assert page.get_by_role('link',name='Official provider listing',exact=True).count() > 0
     assert 'Family' in page.locator('#scope-note').inner_text()
     if code == 'SK':
      source = next(s for s in current['sources'] if s['id']=='sk')
      if source.get('collection_method') == 'service_registry':
       assert 'does not display phone numbers' in page.inner_text('#scope-note')
       if source.get('earlier_phone_count'):
        assert source['earlier_phone_checked_at'][:10] in page.inner_text('#scope-note')
      if source.get('check_failed_at') == 'interactive_registry':
       assert source['checked_at'][:10] in page.inner_text('#scope-note')
       assert 'Check the official registry' in page.inner_text('#scope-note')
       assert page.locator('#scope-note a').get_attribute('href') == source['url']
     if code == 'PE':
      source = next(s for s in current['sources'] if s['id']=='pe')
      assert source['checked_at'][:10] in page.locator('#scope-note').inner_text()
      assert 'reviewed manually' in page.locator('#scope-note').inner_text()
      assert page.locator('#hours').is_disabled()
     page.goto(base+'records/'+code.lower()+'-'+city.lower()+'/')
     page.get_by_role('link',name='Build a '+city+' contact shortlist').click()
     page.locator('.card').first.wait_for()
     assert page.locator('#province').input_value() == code
     count = sum(local_key(r['city']) == local_key(city) for r in rows)
     assert page.locator('#status').inner_text().startswith(f'{count:,} matching')
     page.get_by_role('button',name='Add to shortlist',exact=True).first.click()
     page.reload();page.locator('.card').first.wait_for();page.locator('#saved-only').check()
     assert page.locator('.card').count() == 1
     assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    offline=browser.new_page(java_script_enabled=False,viewport={'width':320,'height':640})
    offline.goto(base)
    assert offline.locator('#query').is_hidden() and offline.locator('#status').is_hidden()
    offline.locator('#official-directory-list summary').click()
    assert offline.locator('#official-directories a').count()==13
    offline.get_by_role('link', name='Browse child-care community guides').click()
    offline.get_by_role('link',name='Halifax',exact=True).click()
    assert offline.get_by_role('heading',name='Providers to call').count()==1
    assert offline.locator('#providers .provider-list li').count()==expected
    if correct: assert offline.locator('#infant-care .provider-list li').count()==correct
    assert offline.evaluate('document.documentElement.scrollWidth<=innerWidth')
    if nl:
     offline.goto(base+'records/nl-happy-valley-goose-bay/')
     assert offline.get_by_role('heading',name='Providers to call').count()==1
     assert offline.locator('#providers .provider-list li').count()==sum(r['city']=='Happy Valley-Goose Bay' for r in nl)
     assert offline.get_by_role('link',name='Official listing',exact=True).count()>0
     assert 'Ages ' in offline.locator('#providers').inner_text()
     assert offline.evaluate('document.documentElement.scrollWidth<=innerWidth')
    if any(r['province']=='NU' for r in current['facilities']):
     offline.goto(base+'records/nu-rankin-inlet/')
     assert offline.locator('#providers .provider-list li').count() == sum(r['province']=='NU' and r['city']=='Rankin Inlet' for r in current['facilities'])
     assert 'Mailing address' in offline.locator('#providers').inner_text()
     assert '04-02-2026 (as printed)' in offline.locator('#providers').inner_text()
     assert 'Copyright © Government of Nunavut' in offline.locator('body').inner_text()
     assert offline.evaluate('document.documentElement.scrollWidth<=innerWidth')
    if any(r['province']=='PE' for r in current['facilities']):
     offline.goto(base+'records/pe-charlottetown/')
     assert offline.locator('#providers .provider-list li').count()==sum(r['province']=='PE' and r['city']=='CHARLOTTETOWN' for r in current['facilities'])
     assert 'browser-reviewed capture' in offline.locator('body').inner_text()
     if offline.locator('#providers summary').count(): offline.locator('#providers summary').first.click()
     assert offline.get_by_role('link',name='Official listing',exact=True).count()>0
     assert offline.evaluate('document.documentElement.scrollWidth<=innerWidth')
    offline.goto(base+'bc-child-care-funding/')
    assert offline.locator('tbody tr').count()==36
    offline.close()
    for width in (320,1200):
     page.set_viewport_size(dict(width=width,height=900))
     check_funding(page,base)
    page.goto(base+'bc-child-care-funding/')
    page.wait_for_selector('#lab')
    page.screenshot(path=str(screenshots/'funding.png'),full_page=True)
    check_shift_chart(browser,base,current)
    check_alberta_archive(browser,base)
    check_location_and_archive(browser,base)
    check_age_results(browser,base)
    check_call_plan(browser,base)
    assert not errors,errors;browser.close()
   print('Browser task, persistence, safe text, source failures and mobile layout passed')
  finally:server.shutdown()
if __name__=='__main__':main()
