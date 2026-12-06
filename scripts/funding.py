"""Build the dated B.C. comparison offline. CI separately flags changes to the guide."""
from datetime import date
import hashlib
from html import escape as h
from http.client import HTTPException
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PATH = 'bc-child-care-funding/'
WEB = Path(__file__).resolve().parents[1] / 'web'


def region_links(stage):
    path = stage / PATH / 'rates.json'
    if not path.exists():
        return {}
    return {city.casefold(): '../../'+PATH+'?'+urlencode({'region':region})
            for region, row in json.loads(path.read_text())['regions'].items() for city in row['cities']}


def check(data):
    try:
        with urlopen(Request(data['url'], headers={'User-Agent':'CoolCode Care Compass (+https://coolcode.ca/carecompass/)'}),timeout=30) as response:
            pdf=response.read(12_000_000)
        return 'matched' if hashlib.sha256(pdf).hexdigest()==data['sha256'] else 'changed'
    except (OSError,HTTPException,ValueError):
        return 'unavailable'


def refresh():
    data=json.loads((WEB/PATH/'rates.json').read_text())
    status=check(data)
    today=date.today().isoformat()
    if status!='matched' or today>data['through']:
        print('::warning::Review the dated BC funding example and latest program guide')
    (WEB/'data/funding-check.json').write_text(json.dumps(dict(checked=today,status=status,edition=data['sha256']),indent=2)+'\n')


def publish(stage,base,live):
    folder=stage/PATH
    data=json.loads((folder/'rates.json').read_text())
    status_path=stage/'data/funding-check.json'
    status=json.loads(status_path.read_text()) if status_path.exists() else {}
    note=''
    if status.get('edition')==data['sha256']:
        when=h(status['checked'])
        if status['status']=='matched':
            note=f'<p>The linked PDF matched the reviewed copy on {when}. A match only checks this edition.</p>'
        else:
            note=f'<p class="alert">The guide changed or could not be verified on {when}. Confirm the rules with B.C. before using this example.</p>'
    rows=[]
    for region,values in data['regions'].items():
        for kind,caps in data['caps'].items():
            for i,age in enumerate(data['ages']):
                median,benchmark,increase=values[kind][i]
                if not all(type(n)==int and n>0 for n in [median,benchmark,increase,caps[i]]):
                    raise ValueError('Review B.C. monthly amounts')
                rows.append(f'<tr><th scope="row">{h(region)} · {kind} · {h(age)}</th><td>${median:,}</td><td>${caps[i]:,}</td><td>${benchmark:,}</td><td>${increase:,}</td></tr>')
    canonical=base+PATH
    meta=f'<link rel="canonical" href="{canonical}"><meta property="og:url" content="{canonical}"><script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script>' if live else ''
    page=(folder/'index.html').read_text()
    for token,value in {'meta':meta,'source':h(data['url']),'reviewed':h(data['reviewed']),'note':note,
                        'rows':'\n'.join(rows),'rates':json.dumps(data).replace('<',r'\u003c')}.items():
        page=page.replace('{{'+token+'}}',value)
    if date.today().isoformat()>data['through']:
        page=page.replace('<p id="term">','<p class="alert">This funding year has ended. Use these figures for historical comparisons only.</p><p id="term">')
    (folder/'index.html').write_text(page)


if __name__=='__main__':
    refresh()
