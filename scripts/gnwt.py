"""Reconcile the GNWT directory and its public location facets before publishing."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import re
from urllib.parse import urljoin

from check_nt_directory import collect_pages, LOCATION, page_range
from directory_html import document
from territories import NT_DIRECTORY, NT_TERMS, SourceUnavailable, identifier, unique
from west_central import record


def field(root, key):
    nodes = list(root.walk('div', 'field--name-field-' + key))
    if not nodes:
        return ''
    if key == 'number':
        return " / ".join(dict.fromkeys(node.text() for node in nodes))
    container, = nodes
    values = list(container.walk(cls='field__item'))
    if len(values) > 1:
        raise ValueError('Multiple GNWT profile values for ' + key)
    return (values[0] if values else container).text()


def details(root):
    location = field(root, 'location')
    kind = field(root, 'program-type')
    participation = field(root, 'participating-in-ccfr-subs')
    if not location or kind not in ('', 'Family Day Home', 'Centre-based', 'Out-of-School'):
        raise ValueError('Unknown GNWT location or program type')
    if participation not in ('', 'Participating in CCFR Subsidy', 'Free for families'):
        raise ValueError('Unknown GNWT subsidy label')
    return location, kind, participation


def inventory(fetch):
    root = document(fetch(NT_DIRECTORY).decode())
    _, _, total = page_range(root)
    facet, = root.walk('div', 'block-facet-block--location')
    filters, counts, listings = {}, {}, {}
    for link in facet.walk('a'):
        if link.attrs.get('data-drupal-facet-item-id') == 'location-reset-all':
            continue
        path = link.attrs['href']
        count = int(link.attrs['data-drupal-facet-item-count'])
        name = link.text().removesuffix(f' ({count})')
        if (not LOCATION.fullmatch(path) or path in filters or not name or name in counts
                or name == link.text() or count < 1):
            raise ValueError('Invalid GNWT directory location')
        filters[path] = name
        counts[name] = count
    if not 1 <= len(filters) <= 60 or sum(counts.values()) != total:
        raise ValueError('GNWT location totals disagree')

    def observe(href, title, row):
        values = (title, *details(row))
        if not title or (selected and selected != values[1]) or listings.setdefault(href, values) != values:
            raise ValueError('GNWT listing disagrees across directory pages')

    selected = None
    all_links = set(collect_pages(NT_DIRECTORY, total, fetch, root, observe=observe))
    local = set()
    for path, selected in filters.items():
        local.update(collect_pages(urljoin(NT_DIRECTORY, path), counts[selected], fetch, observe=observe))
    if len(listings) < total:
        # A location can itself span unstable pages. Public program-type
        # searches can supply missing links, but never lower the required total.
        selected = None
        for link in root.walk('a'):
            path = link.attrs.get('href', '')
            if not re.fullmatch(r'/elcc/licensed-programs\?f%5B0%5D=type%3A[0-9]+', path):
                continue
            count = int(link.attrs['data-drupal-facet-item-count'])
            if not 1 <= count <= total:
                raise ValueError('Invalid GNWT program-type total')
            extra = collect_pages(urljoin(NT_DIRECTORY, path), count, fetch, observe=observe)
            if any(listings[key][2] != link.text().removesuffix(f' ({count})') for key in extra):
                raise ValueError('GNWT program filter and listing disagree')
            if len(listings) >= total:
                break
    # Sorting can change between requests. Repeated links are acceptable only
    # when their union recovers the entire advertised inventory in every town.
    if len(listings) != total or Counter(item[1] for item in listings.values()) != counts:
        raise SourceUnavailable(f'GNWT searches found {len(listings)} distinct links for {total} rows. '
                                'Every location must reconcile before replacing the saved directory.')
    comparison = dict(reported=total, distinct=len(all_links), locations=len(filters),
                      location_distinct=len(local), shared=len(local & all_links),
                      supplemental=len(set(listings) - local - all_links))
    return listings, comparison


def profile(path, listing, fetch):
    url = urljoin(NT_DIRECTORY, path)
    root = document(fetch(url).decode())
    canonical, = [a.attrs['href'] for a in root.walk('link') if a.attrs.get('rel') == 'canonical']
    node, = [a.attrs['href'] for a in root.walk('link') if a.attrs.get('rel') == 'shortlink']
    title, = root.walk('h1')
    if (url != canonical or not re.fullmatch(r'https://gnwt\.ca/node/[0-9]+', node)
            or (title.text(), *details(root)) != listing):
        raise ValueError('GNWT profile and published listing disagree')
    status = field(root, 'status')
    if status not in ('Open', 'Closed'):
        raise ValueError('Unrecognized GNWT licence status')
    if status == 'Closed':
        return node, None
    name, city, kind, participation = listing
    row = record('nt', identifier(node), name, kind or 'Not supplied', '', city, 'NT', '')
    row.update(official_url=canonical, phone=field(root, 'number'), email=field(root, 'contact-email'),
               ccfr='Yes' if participation == 'Participating in CCFR Subsidy' else participation)
    return node, row


def northwest(source, fetch):
    if source['endpoint'] != NT_DIRECTORY or source['licence_url'] != NT_TERMS:
        raise ValueError('Unreviewed GNWT directory or permission page')
    listings, comparison = inventory(fetch)
    with ThreadPoolExecutor(max_workers=4) as pool:
        checked = list(pool.map(lambda path: profile(path, listings[path], fetch), sorted(listings)))
    if len({node for node, _ in checked}) != len(listings):
        raise ValueError('Multiple links refer to the same GNWT profile')
    if inventory(fetch)[0] != listings:
        raise SourceUnavailable('GNWT directory changed during collection')
    rows = unique([row for _, row in checked if row is not None])
    return rows, dict(source_updated=None, coverage_date=None, collection_method='gnwt',
                      source_rows=len(listings), closed_records_excluded=len(listings)-len(rows),
                      directory_comparison=dict(comparison, reviewed_at=datetime.now(timezone.utc).isoformat()))
