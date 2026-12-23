"""Audit GNWT search pagination. This is never a provider import."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from urllib.parse import urljoin

from check_territory import evidence
from directory_html import document
from territories import NT_DIRECTORY, NT_LEGACY, download

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = ROOT / 'data' / 'nt-directory-review.json'
LOCATION = re.compile(r'/elcc/licensed-programs\?f%5B0%5D=location%3A([0-9]+)')


def page_range(dom):
    summary, = dom.walk('div', 'summary-wrapper')
    match = re.search(r'Displaying (\d+) - (\d+) of (\d+)$', summary.text())
    if not match:
        raise ValueError('Unknown GNWT results summary')
    return tuple(map(int, match.groups()))


def collect_pages(url, expected, fetch, first=None, *, observe=None):
    """Follow only consecutive page numbers for this precise public filter."""
    found = []
    for page in range(40):
        next_url = url + (('&' if '?' in url else '?') + 'page=' + str(page) if page else '')
        dom = first if page == 0 and first is not None else document(fetch(next_url).decode())
        start, end, total = page_range(dom)
        rows = list(dom.walk('div', 'views-row'))
        if (total != expected or start != len(found) + 1 or end != len(found) + len(rows)
                or end > total or not rows):
            raise ValueError('Inconsistent GNWT result count')
        for row in rows:
            title, = row.walk('h2', 'teaser-title')
            anchor, = title.walk('a')
            href = anchor.attrs.get('href', '')
            if not re.fullmatch(r'/childcare-establishment/[a-z0-9-]+|/node/[0-9]+', href):
                raise ValueError('Unrecognized GNWT profile link')
            if observe is not None:
                observe(href, anchor.text(), row)
            found.append(href)
        more = [urljoin(url, a.attrs['href']) for a in dom.walk('a') if a.attrs.get('rel') == 'next']
        if end == total:
            if more:
                raise ValueError('Unexpected extra GNWT page')
            return found
        if more != [url + ('&' if '?' in url else '?') + 'page=' + str(page + 1)]:
            raise ValueError('GNWT pagination jumped or changed filter')
    raise ValueError('Review changed GNWT directory size')


def audit(fetch=download):
    dom = document(fetch(NT_DIRECTORY).decode())
    _, _, total = page_range(dom)
    all_links = collect_pages(NT_DIRECTORY, total, fetch, dom)
    block, = dom.walk('div', 'block-facet-block--location')
    filters = {}
    for a in block.walk('a'):
        href = a.attrs.get('href', '')
        if a.attrs.get('data-drupal-facet-item-id') == 'location-reset-all':
            continue
        if not LOCATION.fullmatch(href) or href in filters:
            raise ValueError('Unexpected or duplicate GNWT location filter')
        count = int(a.attrs['data-drupal-facet-item-count'])
        if count <= 0:
            raise ValueError('Empty GNWT location filter')
        filters[href] = count
    if not 1 <= len(filters) <= 60 or sum(filters.values()) != total:
        raise ValueError('Location filters do not add up to the GNWT total')
    local_links = []
    for path, count in filters.items():
        local_links.extend(collect_pages(urljoin(NT_DIRECTORY, path), count, fetch))
    # Keep aggregate counts only. Even a matching set would still need an
    # independent licence-status, identity and contact review.
    return dict(reported=total, distinct=len(set(all_links)), locations=len(filters),
                location_distinct=len(set(local_links)), shared=len(set(local_links) & set(all_links)))


def matching_review(source, rows):
    if source['endpoint'] != NT_LEGACY or not RECEIPT.is_file():
        return None
    review = json.loads(RECEIPT.read_text())
    if review['directory'] == NT_DIRECTORY and review['baseline'] == evidence(source, rows):
        return review['comparison']


def review(fetch=download):
    data = json.loads((ROOT / 'web/data/latest.json').read_text())
    source = next(s for s in data['sources'] if s['id'] == 'nt')
    rows = [r for r in data['facilities'] if r['source'] == 'nt']
    if source['endpoint'] == NT_DIRECTORY:
        print('GNWT search comparison only', audit(fetch))
        return
    if source['endpoint'] != NT_LEGACY or source['record_count'] != len(rows):
        raise ValueError('Expected the complete legacy GNWT capture')
    summary = audit(fetch)
    summary['reviewed_at'] = datetime.now(timezone.utc).isoformat()
    receipt = dict(directory=NT_DIRECTORY, baseline=evidence(source, rows), comparison=summary)
    RECEIPT.write_text(json.dumps(receipt, indent=2) + '\n')
    print('GNWT search comparison', summary)


if __name__ == '__main__':
    review()
