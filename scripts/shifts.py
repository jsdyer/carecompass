"""Pre-render the same Ontario licence options the provider finder can open."""
from collections import Counter
from datetime import date
from html import escape
from urllib.parse import urlsplit

from communities import anchor

OPTIONS = {"overnight": "Overnight", "weekend": "Weekend"}
KINDS = (
    ("agency", "Home child care agency (office)", "Agencies"),
    ("centre", "Child Care Centre", "Centres"),
)


def licence_counts(rows, key):
    selected = [row for row in rows if row["operating"].get(key) is True]
    types = Counter(row["type"] for row in selected)
    if set(types) - {kind for _, kind, _ in KINDS}:
        raise ValueError("Review new Ontario licence types before grouping care options")
    return len(selected), types


def panel(rows, key, default):
    total, counts = licence_counts(rows, key)
    link = f"?province=ON&amp;hours={key}"
    label = OPTIONS[key]
    shown = "" if default == key else " hidden"
    items = []
    for slug, kind, name in KINDS:
        count = counts[kind]
        fraction = count / total if total else 0
        bar = (f'<span>{name}</span><span class="shift-track" aria-hidden="true">'
               f'<i style="width:{fraction:.5%}"></i></span><strong>{count:,}</strong>')
        if count:
            items.append(f'<a class="shift-row" href="{link}&amp;licence={slug}#status" '
                         f'data-kind="{slug}" aria-label="See {count:,} {name.lower()} · {label}">{bar}</a>')
        else:
            items.append(f'<span class="shift-row">{bar}</span>')
    noun = "licence lists" if total == 1 else "licences list"
    heading = f'{total:,} {noun} {key} care'
    if total:
        heading = f'<a class="shift-all" href="{link}#status">{heading} →</a>'
    return f'<div data-view="{key}"{shown}><h2>{heading}</h2>{"".join(items)}</div>'


def shift_card(capture, default):
    if default not in OPTIONS:
        raise ValueError("Choose overnight or weekend for default_shift")
    source = next((s for s in capture["sources"] if s["id"] == "on"), None)
    if not source or not source.get("coverage_date") or not source.get("resource_url"):
        return ""
    resource = urlsplit(source["resource_url"])
    if resource.scheme != "https" or resource.netloc != "data.ontario.ca":
        raise ValueError("Review Ontario workbook link")
    rows = [r for r in capture["facilities"] if r["source"] == "on"]
    if not rows:
        return ""
    if len(rows) != source["record_count"] or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Check Ontario active licence totals and IDs")
    edition = date.fromisoformat(source["coverage_date"]).strftime("%d %b %Y")
    retained = ' · Earlier verified file' if source.get('check_status') == 'retained' else ''
    tabs = ''.join(f'<button type="button" data-shift="{key}" aria-pressed="{str(key == default).lower()}" '
                   f'aria-controls="shift-bars">{value}</button>' for key, value in OPTIONS.items())
    charts = ''.join(panel(rows, key, default) for key in OPTIONS)
    return f'''<section id="shift-card" aria-label="Who lists care after hours in Ontario?" data-capture="{escape(capture['base_capture_sha256'])}">
<div class="shift-sky">
  <span>Ontario · {edition}{retained}</span>
</div>
<div id="shift-bars" aria-live="polite" aria-atomic="true">{charts}</div>
<div class="shift-picker" role="group" aria-label="Compare licence options">{tabs}</div>
<p>Home child care agencies list their offices. Call to confirm location, hours and openings.</p>
<details><summary>Source and licence counts</summary>
<p>Ontario lists {len(rows):,} active licences. In the {anchor(source['resource_url'], "Ontario workbook (XLSX)")}, select Active in Licence Status.
Count each Licence Number once if Program Option includes the selected term, grouped by Program Type Desc.
Bars show each group’s share of matches. A licence can list both options. A missing option leaves hours unknown.</p>
<p>Contains information from {anchor(source['url'], "Government of Ontario")} licensed under the
{anchor(source['licence_url'], source['licence'])}.</p></details>
</section>'''
