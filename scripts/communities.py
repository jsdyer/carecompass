"""Build self-contained child-care locality guides from the validated public capture."""
from collections import Counter, defaultdict
from html import escape
from itertools import groupby
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from xml.etree import ElementTree as ET
import json
import re
import unicodedata

LEGACY_NAMES = {"BC": "British Columbia", "NS": "Nova Scotia"}
AGE_LABELS = {"under36": "Under 3", "preschool": "Preschool age", "school": "School age"}
DETAILED_AGE_LABELS = {"infant": "Infant", "toddler": "Toddler", "preschool": "Preschool age", "school": "School age"}
PROGRAM_LABELS = {"full_day": "Full day", "part_day": "Part day", "preschool": "Preschool program", "school": "School-age program"}
HOUR_LABELS = {"weekend": "Weekends", "early": "Before 6 a.m.", "late": "After 7 p.m.", "overnight": "Overnight"}


def directory_city(value, code, name):
    """Use the same province-qualified locality groups as the interactive filter."""
    def suffix(s):
        text = " ".join(s.split()).replace(".", "").casefold()
        return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    region = {suffix(code), suffix(name)}
    value = value.strip()
    for divider in re.finditer(r",\s*|\s+-\s+|\s+", value):
        if divider.start() and suffix(value[divider.end():]) in region:
            return value[:divider.start()].strip()
    return value


def local_key(value):
    """Match published locality variants while retaining separate named communities."""
    value = re.sub(r",\s*(?:(?:AB|BC|MB|NB|NL|NS|NT|NU|ON|PE|QC|SK|YT)\.?)?\s*$", "", value.strip(), flags=re.I)
    folded = "".join(c for c in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(c))
    folded = folded.replace("ı", "i")
    return re.sub(r"[^a-z0-9]+", "-", folded).strip("-")


def anchor(url, title, css=""):
    attr = f' class="{css}"' if css else ""
    return f'<a href="{escape(url, quote=True)}"{attr}>{escape(title)}</a>'


def render(stage, canonical_root, path, title, description, content, live):
    folder = stage / path
    folder.mkdir(parents=True, exist_ok=True)
    back = "../" * len(Path(path).parts)
    canonical = f'<link rel="canonical" href="{canonical_root}{path}">' if live else ""
    directory = anchor(back + "records/", "Community guides")
    meta = '<script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script>' if live else ""
    (folder / "index.html").write_text(f'''<!doctype html>
<html lang="en-CA"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} · Care Compass</title><meta name="description" content="{escape(description, quote=True)}">
{canonical}<meta name="theme-color" content="#692143"><link rel="icon" type="image/svg+xml" href="{back}care-pin.svg"><link rel="stylesheet" href="{back}style.css"><script defer src="{back}guide-search.js"></script>{meta}</head><body class="community-guide" data-tool-id="carecompass">
<header><nav aria-label="Navigation">{anchor(back, "Care Compass")} · {directory}</nav><h1>{escape(title)}</h1></header>
<main>{content}</main><footer>{anchor(back, "Search the full child-care directory")} {anchor("https://coolcode.ca/", "CoolCode.ca")}</footer></body></html>''', encoding="utf-8")


def joined_names(names):
    names = list(names)
    if len(names) < 2:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def province_sources(data):
    active = {r["province"] for r in data["facilities"]}
    return {s["id"].upper(): s for s in data["sources"] if s["id"].upper() in active}


def province_name(code, source):
    return source.get("province_name") or LEGACY_NAMES.get(code, code)


def facts(rows, field, labels, base):
    counts = Counter(key for r in rows for key in labels if r[field].get(key) is True)
    parameter = {"ages": "age", "programs": "program", "operating": "hours"}[field]
    parts = []
    for key, label in labels.items():
        if all(r[field].get(key) is None for r in rows):
            continue
        count = counts[key]
        item = anchor(base + "&" + parameter + "=" + key, label) if count else escape(label)
        parts.append(f"<li><b>{count:,}</b>{item}</li>")
    return '<ul class="facts">' + "".join(parts) + "</ul>"


def display_words(text, words):
    # Only recase reviewed, unambiguous words in strings supplied in all capitals.
    if not text or text != text.upper():
        return text
    return re.sub(r"[^\W\d_]+(?:[’'ʼ-][^\W\d_]+)*", lambda m: words.get(m[0], m[0]), text)


def phone_link(raw):
    phone = str(raw or "").strip()
    match = re.fullmatch(
        r"(?:\+?1[\s.()-]*)?\(?([2-9]\d{2})\)?[ .-]*([2-9]\d{2})[ .-]*(\d{4})"
        r"(?:\s*[,;]?\s*(?:ext(?:ension)?\.?|x|poste|#|ext=)\s*(\d{1,9}))?", phone, re.I)
    if not match:
        parts = re.split(r"(\s+(?:/|or)\s+)", phone)
        if len(parts) > 1:
            return "".join(escape(part) if index % 2 else phone_link(part) for index, part in enumerate(parts))
        return escape(phone)
    area, prefix, number, extension = match.groups()
    label = f"({area}) {prefix}-{number}"
    href = "tel:+1" + area + prefix + number
    if extension:
        label += " ext. " + extension
        href += ";ext=" + extension
    return anchor(href, label)


def listing_contacts(row):
    links = []
    if phone := phone_link(row.get("phone")):
        links.append(phone)
    email = row.get("email", "")
    if email and re.fullmatch(r"[^\s<>@?]+@[^\s<>@?]+\.[^\s<>@?]+", email):
        links.append(anchor("mailto:" + email, email))
    if row.get("website") and urlsplit(row["website"]).scheme in ("https", "http"):
        links.append(anchor(row["website"], "Provider website"))
    if row.get("province") == "NT" and (row.get("official_url") or "").startswith("https://www.ece.gov.nt.ca/en/"):
        links.append(anchor("https://gnwt.ca/elcc/licensed-programs", "Search the NWT directory"))
    elif row.get("official_url") and urlsplit(row["official_url"]).scheme in ("https", "http"):
        links.append(anchor(row["official_url"], "Search Ontario’s finder" if row.get("province") == "ON" else "Official listing"))
    coords = None if row.get("location_withheld") else row.get("coordinates")
    if coords and len(coords) == 2 and all(isinstance(n, (float, int)) for n in coords):
        lon, lat = coords
        links.append(anchor(f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=17/{lat}/{lon}", "View map"))
    if row.get("excluded_point"):
        links.append("Map omitted. Different communities share this point. Confirm the address before travelling.")
    if not row.get("phone"):
        links.insert(0, "No matched phone. Search by name and street." if row.get("province") == "ON"
                     else "Phone not supplied. Try email." if email else "Phone not supplied")
    if row.get("id"):
        links.append(anchor("../../?" + urlencode({"provider": row["id"]}) + "#status", "Provider details", "provider-link"))
    return '<span class="provider-actions">' + "".join("<span>" + item + "</span>" for item in links) + "</span>"


def listing_sort_key(name):
    start = next((i for i, char in enumerate(name) if char.isalnum()), len(name))
    return "".join(c for c in unicodedata.normalize("NFKD", name[start:].casefold())
                   if not unicodedata.combining(c))


def providers(rows, age_labels, words, city, *, always_flat=False):
    result = []
    def by_name(row):
        key = listing_sort_key(row["name"])
        tokens = tuple((1, int(token)) if token.isascii() and token.isdigit() else (0, token)
                       for token in re.split(r"([0-9]+)", key))
        return tokens, row["id"]
    sorted_rows = sorted(rows, key=by_name)
    for r in sorted_rows:
        tags = [label for k, label in age_labels.items() if r["ages"].get(k)]
        if r.get("type"):
            tags.insert(0, r["type"])
        if r.get("province") in {"NL", "YT", "PE", "SK"} and r.get("age_range"):
            tags.append(r["age_range"])
        if r.get("province") == "NS":
            tags.extend(label for k, label in PROGRAM_LABELS.items() if r["programs"].get(k))
        if r.get("languages") and r["province"] in ("NB", "ON", "MB", "PE", "SK"):
            tags.append(r["languages"])
        if r.get("contact_note"):
            tags.append(r["contact_note"])
        if r.get("address_kind"):
            tags.append(r["address_kind"] + "; confirm the care location")
        if r.get("source_edition"):
            tags.append("Source edition: " + r["source_edition"])
        if r.get("ccfr"):
            tags.append("CCFR subsidy: " + r["ccfr"] + "; confirm current fees")
        if r.get("ccfr_note"):
            tags.append(r["ccfr_note"])
        name = display_words(r["name"], words)
        detail = "<small>" + escape(" · ".join(tags)) + "</small>" if tags else ""
        if r.get("name_source_url") and urlsplit(r["name_source_url"]).scheme in {"http", "https"}:
            detail += "<small>" + anchor(r["name_source_url"], "Provider’s published name") + "</small>"
        address = r.get("address", "")
        if address:
            parts = [city if local_key(part) == local_key(city) and part == part.upper() else display_words(part, words)
                     for part in (part.strip() for part in address.split(","))]
            address = re.sub(r"\b([A-Z]\d[A-Z])\s?(\d[A-Z]\d)\b", lambda m: f"{m[1]} {m[2]}".upper(), ", ".join(parts), flags=re.I)
            detail += "<small>" + escape(address) + "</small>"
        key = listing_sort_key(name)
        initial = key[:1].upper() or "#"
        html = f"<li><span>{escape(name)}{detail}</span>{listing_contacts(r)}</li>"
        result.append((initial, html))
    if len(rows) <= 20 or always_flat:
        return '<ul class="provider-list">' + "".join(x[1] for x in result) + "</ul>"
    output = ""
    for first, group in groupby(result, key=lambda x: x[0]):
        group = list(group)
        output += (f'<details><summary>{escape(first)} · {len(group)} listings</summary><ul class="provider-list">'
                   + "".join(x[1] for x in group) + "</ul></details>")
    return output


def place_links(places, prefix):
    return '<ul class="place-list">' + "".join(
        "<li>" + anchor(prefix + slug + "/", city) + f"<small>{len(rows):,} facility listings</small></li>"
        for slug, city, rows in places) + "</ul>"


def place_page(province, city, rows, source, checked, others, words, official, fee_href=None):
    name = province_name(province, source)
    title = f"Licensed child care in {city}, {province}"
    query = "../../?" + urlencode({"province": province, "community": city})
    desc = (f"Explore {len(rows):,} child-care facility listings in {city}, {province}. "
            "Find providers in the official directory and build a contact shortlist.")
    count = len(rows)
    summary = ""
    if province == "BC":
        types = Counter(r.get("type") for r in rows)
        summary += (f'<p>The directory identifies {types["Licensed Group"]:,} licensed group and '
                    f'{types["Licensed Family"]:,} licensed family care listings here. It covers providers receiving provincial funding.</p>')
    elif province == "NS" and any(r["programs"].get("full_day") is not None for r in rows):
        summary += (f'<p>{sum(r["programs"].get("full_day") is True for r in rows):,} list a full-day program. '
                    'Check which ages that program serves with the provider.</p>')
    elif province not in {"AB", "ON", "QC"} and source.get("coverage"):
        summary += f'<p>{escape(source["coverage"])}</p>'
    if province in {"NB", "AB", "ON", "QC"}:
        types = Counter(r["type"] for r in rows if r.get("type"))
        if types:
            breakdown = joined_names(f"{kind} ({number:,})" for kind, number in sorted(types.items()))
            summary += f"<p>Published listing types in this community include {escape(breakdown)}.</p>"
    if province == "AB" and source.get("inspections"):
        summary += ("<p>Open a listing in Care Compass to see inspection dates, reasons and findings. "
                    "Save programs to compare changes in licensed places. Contact providers about openings.</p>")
    if province in {"AB", "ON"} and any("home" in r.get("type", "").casefold() for r in rows):
        summary += ("<p>Home child-care listings can refer to an agency office. Contact the agency to ask "
                    "which homes it oversees near you and where care would take place.</p>")
    if province == "QC":
        summary += ("<p>This directory covers centres de la petite enfance (CPE) and garderies en installation. "
                    "To look for care in a family home, use the provincial directory below.</p>")
    if (province, city) == ("BC", "Langley"):
        summary += "<p>The source uses Langley addresses for both the City and the Township. Check the address when planning your trip.</p>"
    elif (province, city) == ("NS", "Halifax"):
        summary += "<p>Dartmouth, Bedford and other separately named communities in Halifax Regional Municipality have their own listings.</p>"
    elif (province, city) in {("QC", "Montréal"), ("ON", "Toronto"), ("ON", "Ottawa")}:
        summary += "<p>The province lists some neighbourhoods under their own locality names. The number above covers this address locality only.</p>"
    fees = anchor(fee_href, "Compare B.C. child care fees") if fee_href else ""
    body = (f'<p><strong>{count:,} listing{"s" if count != 1 else ""}</strong> · Checked {escape(checked[:10])}</p>'
            '<p class="guide-limit">Call to confirm openings.</p>'
            '<div class="guide-search" hidden><label for="guide-query">Find a provider</label>'
            '<input id="guide-query" type="search" placeholder="Name or street" autocomplete="off">'
            '<div id="guide-hits" role="status"></div><ul class="provider-list" id="guide-matches"></ul>'
            '<button type="button" id="guide-more" hidden>Show more matches</button></div>'
            '<p class="guide-actions">' + anchor("#providers", "Browse providers", "guide-primary")
            + anchor(query, f"Build a {city} contact shortlist") + fees + "</p>"
            + ('<details><summary>Directory coverage in ' + escape(city) + '</summary>' + summary + '</details>' if summary else "")
            + '<details><summary>Ages and services</summary>')
    split_ages = any(r["ages"].get(k) is not None for r in rows for k in ("infant", "toddler"))
    age_labels = DETAILED_AGE_LABELS if split_ages else AGE_LABELS
    explain = ("The province lists infant and toddler care separately. A facility can serve both. "
               "Ask about your child’s age and intended start date." if split_ages else
               "One listing can serve several age groups. Under 3 includes infant or toddler care. Ask about your child’s exact age and start date.")
    if province == "NB":
        explain = ("The province reports licensed capacity for infants, preschoolers and school-age children. "
                   "Each count below is the number of facilities with licensed places for that age group. "
                   "Contact the provider about openings and age cutoffs.")
    if province == "MB":
        explain = ("The provincial profiles use infant (0–2), nursery or preschool (2–6), and school-age (6–12) groups. "
                   "Under 3 matches explicitly listed infant care. Ask the provider about toddler places.")
    if province == "QC":
        explain = ("Infant care counts centre listings with licensed places for poupons (children under 18 months). "
                   "Contact the centre about your child’s age and current availability.")
    if province == "NL":
        explain = ("Under 3 counts centres whose published minimum age is below 36 months. "
                   "It does not mean every age under 3 is accepted. Each provider listing below retains the exact age range. "
                   "The source does not publish separate infant, toddler, preschool or school-age flags.")
    if province == "YT":
        explain = ("Counts match age groups explicitly named by Yukon. A phrase such as ‘infants and older’ "
                   "does not establish every older age group. Read the provider’s exact wording and confirm age limits.")
    if province == "NS" and not split_ages:
        explain += " This edition does not distinguish infant and toddler listings."
    missing = sum(all(r["ages"].get(k) is None for k in age_labels) for r in rows)
    if missing != count:
        body += ("<section><h2>Which ages do providers list?</h2>"
                 f"<p>{explain}</p>" + facts(rows, "ages", age_labels, query))
        if missing:
            body += (f"<p>{missing:,} of the {count:,} listings have no age information. Include those providers in your calls "
                     "if the age filter gives you few matches.</p>")
        body += "</section>"
    else:
        body += "<p>Age groups are unavailable for these listings. Ask providers which ages they serve.</p>"
    if any(r["operating"].get(key) is not None for r in rows for key in HOUR_LABELS):
        known = sum(any(r["operating"].get(key) is not None for key in HOUR_LABELS) for r in rows)
        body += (f"<section><h2>Who lists care outside regular weekday hours?</h2><p>{known:,} of {count:,} listings supply "
                 "information about those operating patterns. Ask about the days and times you need.</p>"
                 + facts(rows, "operating", HOUR_LABELS, query) + "</section>")
    if province != "BC" and any(r["programs"].get(key) is not None for r in rows for key in PROGRAM_LABELS):
        body += ("<section><h2>Published care programs</h2><p>Choose a program to see matching providers. "
                 "For school-age care, ask which schools the provider serves and whether it offers pickup.</p>"
                 + facts(rows, "programs", PROGRAM_LABELS, query) + "</section>")
    if province in {"NB", "ON", "MB", "PE", "SK"}:
        languages = Counter()
        for r in rows:
            tokens = {v.strip().lower() for v in (r.get("languages") or "").split(",")}
            english = bool(tokens & {"english", "bilingual"})
            french = bool(tokens & {"french", "bilingual"})
            languages.update(label for label, match in (("English", english), ("French", french),
                                                         ("Bilingual", english and french)) if match)
        links = []
        for label, total in languages.items():
            if total:
                link = anchor(query + "&language=" + label.lower(), label if label != "Bilingual" else "Both English and French")
                links.append(f"<li><b>{total:,}</b>{link}</li>")
        if links:
            body += ("<section><h2>Language of service</h2><p>A listing that names both languages appears in the English and French counts.</p>"
                     '<ul class="facts">' + "".join(links) + "</ul></section>")
    body += "</details>"
    if split_ages:
        infant_rows = [r for r in rows if r["ages"].get("infant") is True]
        if infant_rows:
            body += (f'<section id="infant-care"><h2>Infant care in {escape(city)}</h2>'
                     f'<details><summary>Show {len(infant_rows):,} infant-care listings</summary>'
                     + providers(infant_rows, age_labels, words, city, always_flat=True) + '</details></section>')
    supplied_phone = any(r.get("phone") for r in rows)
    heading = "Providers to call" if supplied_phone else "Provider listings"
    if province in {"MB", "ON"} and any(r.get("email") for r in rows):
        heading = "Contact providers"
    body += f'<section id="providers"><h2>{heading}</h2>'
    if province in {"MB", "ON"}:
        links = []
        for field, label in (("phone", "with a phone"), ("email", "with email")):
            total = sum(bool(r.get(field)) for r in rows)
            if total:
                links.append(anchor(query + "&contact=" + field, f"Show {total:,} {label}"))
        if links:
            body += "<p>" + " · ".join(links) + "</p>"
        if province == "MB":
            body += "<p>Some Manitoba providers publish only an email. Check the official listing for updates.</p>"
        elif source.get("phone_note"):
            body += "<p>" + escape(source["phone_note"]) + " " + anchor(source["phone_terms"], "Phone source reuse terms") + "</p>"
    if not supplied_phone and not source.get("phone_note") and province != "MB":
        body += "<p>This directory supplies no phone numbers for these listings. Use a provider’s name and address to find its contact details.</p>"
    mapped = sum(bool(r.get("coordinates")) and not r.get("location_withheld") for r in rows)
    if mapped:
        body += f"<p>{mapped:,} of {len(rows):,} listings have map links.</p>"
    else:
        body += "<p>No map points are available for these listings. Check the address with the provider.</p>"
    if province == "ON" and source.get("phone_url"):
        lookup = anchor(source["phone_url"], "Search Ontario’s finder")
        body += (f"<p>Ontario’s spreadsheet omits phone numbers and licensed capacity. {lookup} "
                 "by provider name and match the street address to check the listing.</p>")
        if any(row.get("type") == "Child Care Centre" for row in rows):
            body += ("<p>A centre can use a room for either its primary or alternate age group. "
                     "Don’t add the two limits. Ask which age group uses the room now.</p>")
    elif official and official.get("url"):
        body += "<p>" + anchor(official["url"], f"Open the official {name} child-care lookup") + "</p>"
    if province != "BC":
        body += "<p>The directory does not report current openings. Ask about available places, fees, schedules and waitlists.</p>"
    else:
        body += "<p>Contact providers to confirm fees, hours and available places.</p>"
    body += providers(rows, age_labels, words, city) + "</section>"
    if others:
        body += "<section><h2>Other communities to compare</h2>" + place_links(others, "../") + "</section>"
    if (province, city) == ("NS", "Halifax"):
        body += "<p>" + anchor("https://coolcode.ca/field-notes/comparing-halifax-rent-and-child-care/", "Compare Halifax rent and child care before a move") + "</p>"
    if province in {"YT", "NT", "NU"}:
        body += ("<p>" + anchor("https://coolcode.ca/topics/moving-and-settling-in-canada/", "Plan a move within Canada")
                 + " · " + anchor("https://coolcode.ca/movebench/", "Compare your moving budget")
                 + " · " + anchor("https://coolcode.ca/field-notes/finding-child-care-in-canadas-territories/", "Read the territorial child-care field note") + "</p>")
    if province in {"PE", "SK"}:
        body += ("<p>" + anchor("https://coolcode.ca/topics/moving-and-settling-in-canada/", "Plan a move within Canada")
                 + " · " + anchor("https://coolcode.ca/movebench/", "Compare your moving budget")
                 + " · " + anchor("https://coolcode.ca/field-notes/finding-child-care-in-pei-and-saskatchewan/", "Read the PEI and Saskatchewan child-care field note") + "</p>")
    edition = source.get("coverage_date")
    date = source.get("source_updated")
    timing = (f"Source coverage: {escape(edition)}. " if edition else "The source does not supply a whole-directory edition date. ")
    if date:
        timing += f"Source data updated {escape(date[:10])}. "
    body += (f'<section class="sources"><h2>Source and dates</h2><p>{anchor(source["url"], source["name"])}. '
             + timing + f'Directory checked {escape(checked[:10])}. Call to confirm current availability.</p>')
    if source.get("check_status") == "retained":
        if province == "MB" and source.get("check_failed_at") == "short_inventory" and source.get("finder_comparison"):
            matched = source["finder_comparison"]["matched"]
            total = source["record_count"]
            when = escape(source["last_attempt_at"][:10])
            body += (f"<p>On {when} the provincial finder returned an unusually short list of matches. "
                     f"Across Manitoba, {matched:,} of the {total:,} earlier listings still appeared as operating. "
                     "A missing listing does not mean the provider closed. Check with the provider.</p>")
        else:
            body += "<p>The latest source check could not complete. These listings retain their last verified date; check the official directory for changes.</p>"
        if source.get("check_failed_at") == "directory_moved":
            body += "<p>The NWT directory moved. Confirm listings and fees with the provider.</p>"
        if source.get("check_failed_at") == "interactive_registry":
            body += "<p>Saskatchewan changed its search page. Check the official registry above for current centres and contact details.</p>"
    if source.get("refresh_method") == "browser_review":
        body += "<p>This is a browser-reviewed capture, not a daily registry feed. Later builds preserve its review date. Open the official centre profile for changes and waiting-list registration.</p>"
    if source.get("coverage") and province in {"AB", "ON", "QC"}:
        body += "<p>" + escape(source["coverage"]) + "</p>"
    if source.get("sites_url"):
        update = source.get("sites_source_updated")
        body += "<p>Contact and map details: " + anchor(source["sites_url"], source["sites_name"]) + ". "
        if update:
            body += f"Source updated {escape(update[:10])}. "
        body += "</p>"
    if source.get("attribution"):
        body += "<p>" + escape(source["attribution"]) + "</p>"
    used_documents = {r.get("official_url") for r in rows}
    for doc in source.get("documents", []):
        if doc["url"] in used_documents:
            body += "<p>" + anchor(doc["url"], doc["region"] + " contact list") + ": edition " + escape(doc["edition"]) + ".</p>"
    body += "<p>" + anchor(source["licence_url"], ("Workbook · " if source.get("phone_note") else "") + source["licence"]) + "</p></section>"
    return title, desc, body


def build_guides(stage, tool, live, extra_paths=()):
    import funding
    fee_links = funding.region_links(stage)
    data = json.loads((stage / "data/latest.json").read_text())
    config = json.loads((stage / "config.json").read_text())
    groups = config["community_guides"]
    official = {item["province"]: item for item in config.get("official_directories", [])}
    display_file = stage / "display-words.json"
    words = json.loads(display_file.read_text()) if display_file.exists() else {}
    base = "https://coolcode.ca" + tool["url"]
    sources = province_sources(data)
    rows = defaultdict(list)
    towns = set()
    for facility in data["facilities"]:
        code = facility["province"]
        city = directory_city(facility.get("city") or "", code, province_name(code, sources.get(code, {})))
        # Keep address-like or missing locality fields out of the public lookup.
        if city and not re.search(r'[0-9@#]', city):
            towns.add((code, city))
        excluded = config.get("excluded_map_points", {}).get(facility["province"], [])
        if facility.get("coordinates") in excluded:
            facility = dict(facility, coordinates=None, excluded_point=True)
        rows[(code, local_key(city))].append(facility)
    # Filters can also be opened by exact community outside the curated guide list.
    (stage / 'data/communities.json').write_text(json.dumps(sorted(towns), ensure_ascii=False), encoding='utf-8')
    paths = ["records/", *extra_paths]
    sections, options, navigation = [], [], []
    for province, regions in groups.items():
        source = sources.get(province)
        if source is None:
            continue
        name = province_name(province, source)
        province_sections, province_options = [], []
        for region, names in regions.items():
            places = [(province.lower() + "-" + local_key(name), name, rows[province, local_key(name)]) for name in names]
            places = [place for place in places if place[2]]
            if not places:
                continue
            province_sections.append("<section><h3>" + escape(region) + "</h3>" + place_links(places, "") + "</section>")
            for slug, city, records in places:
                path = "records/" + slug + "/"
                if path in paths:
                    raise ValueError("Duplicate community slug: " + slug)
                paths.append(path)
                others = [place for place in places if place[0] != slug]
                fee_href = None
                if province == "BC" and funding.PATH in extra_paths:
                    fee_href = fee_links.get(city.casefold(), "../../" + funding.PATH)
                title, desc, body = place_page(province, city, records, sources[province],
                    source.get("checked_at", data["checked_at"]), others, words, official.get(province), fee_href)
                render(stage, base, path, title, desc, body, live)
                fee_path = fee_links.get(city.casefold()) if province == "BC" else None
                fee_attr = f' data-fees="{escape(fee_path.removeprefix("../../"))}"' if fee_path else ""
                province_options.append(f'<option data-province="{province}" value="{escape(slug)}"{fee_attr}>{escape(city)}</option>')
        if province_sections:
            navigation.append(anchor("#" + province.lower(), name))
            if province == "BC" and funding.PATH in extra_paths:
                province_sections.insert(0, '<p>' + anchor("../"+funding.PATH, "B.C. child care funding calculator") + '</p>')
            sections.append(f'<h2 id="{province.lower()}">{escape(name)}</h2>' + "".join(province_sections))
            options.append(f'<optgroup label="{escape(name, quote=True)}">' + "".join(province_options) + "</optgroup>")
    body = ('<div class="guide-search" hidden><label for="guide-query">Find a community</label>'
            '<input id="guide-query" type="search" placeholder="Try Langley or Halifax" autocomplete="off">'
            '<div id="guide-hits" role="status"></div><ul class="place-list" id="guide-matches"></ul>'
            '<button type="button" id="guide-more" hidden>Show more matches</button></div>'
            "<p>For smaller communities, search the full directory.</p>"
            '<p class="guide-actions">' + "".join(navigation) + anchor("../", "Search all facilities") + '</p>' + "".join(sections))
    render(stage, base, "records/", "Find licensed child care by community",
           "Explore provincial and territorial child-care directories by community. Find local providers, check which details are published and prepare a contact shortlist.", body, live)
    if live:
        sitemap = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
        for path in sorted(paths):
            ET.SubElement(ET.SubElement(sitemap, "url"), "loc").text = base + path
        ET.ElementTree(sitemap).write(stage / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    return "".join(options)
