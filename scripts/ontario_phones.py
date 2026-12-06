"""Match public Find Licensed Child Care contacts to Ontario's separate workbook."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
from http.client import HTTPException
from http.cookiejar import CookieJar
import json
from pathlib import Path
import re
import time
import unicodedata
from urllib.parse import urlencode, urljoin
from urllib.request import build_opener, HTTPCookieProcessor

ROOT = Path(__file__).resolve().parents[1]
FINDER = "https://www.earlyyears.edu.gov.on.ca/LCCWWeb/childcare/search.xhtml?lang=en&redirect=false"
TERMS = "https://www.ontario.ca/page/copyright-information"
FILE = "ontario-phones.json"
PHONE = re.compile(r"\([2-9]\d\d\) [2-9]\d\d-\d{4}(?: (?:ext\.?|x) ?\d{1,9})?", re.I)


def key(name, address):
    # Preserve word and number boundaries, including suite and civic numbers.
    def norm(value):
        folded = "".join(ch for ch in unicodedata.normalize("NFD", value.casefold())
                         if not unicodedata.combining(ch))
        return " ".join(re.findall(r"[^\W_]+", folded))
    name, address = norm(name), norm(re.sub(r"([A-Za-z]\d[A-Za-z])\s*(\d[A-Za-z]\d)$", r"\1\2", address))
    if not name or not re.search(r".+ on [klmnp]\d[a-z]\d[a-z]\d$", address):
        return None
    return sha256((name + "|" + address).encode()).hexdigest()[:24]


class Form(HTMLParser):
    """Read the public list form, its paging state and the six result columns."""
    def __init__(self, html):
        super().__init__()
        self.action = None
        self.active = self.next = self.listing = False
        self.fields, self.rows, self.cells, self.headers = {}, [], [], []
        self.paging = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form":
            self.active = a.get("id") == "enterAppForm"
            if self.active:
                self.action = urljoin(FINDER, a["action"])
        if not self.active:
            return
        if tag == "input" and a.get("name") and a.get("type") in ("hidden", "text"):
            self.fields[a["name"]] = a.get("value", "")
        if tag == "th" and a.get("aria-label"):
            self.headers.append(a["aria-label"])
        if tag == "tr":
            self.cells, self.listing = [], False
        if tag == "br" and self.cells:
            self.cells[-1].append("|")
        if tag == "td":
            self.cells.append([])
        if tag == "a":
            if "enterAppForm:inspectionList:" in a.get("onclick", ""):
                self.listing = True
            if a.get("id") == "enterAppForm:nextPage":
                self.next = True

    def handle_comment(self, value):
        # The ministry includes the total and page count in its pagination comment.
        if self.active and (match := re.search(r"\[\d+ / \d+ \(\d+\)\]", value)):
            self.handle_data(match[0])

    def handle_data(self, value):
        if self.active:
            if match := re.fullmatch(r"\[(\d+) / (\d+) \((\d+)\)\]", value.strip()):
                self.paging = tuple(map(int, match.groups()))
            if self.cells:
                self.cells[-1].append(value)

    def handle_endtag(self, tag):
        if tag == "tr" and self.active and self.listing:
            if len(self.cells) != 6:
                raise ValueError("Ontario finder columns changed")
            fields = [" ".join(" ".join(parts).split()) for parts in self.cells]
            self.rows.append((fields[0], fields[3], fields[4]))
            self.listing = False
        if tag == "form":
            self.active = False


def collect():
    session = build_opener(HTTPCookieProcessor(CookieJar()))
    def request(url, fields=None):
        if url.split("?")[0] not in (FINDER.split("?")[0], urljoin(FINDER, "searchResults.xhtml")):
            raise ValueError("Unexpected Ontario finder form")
        with session.open(url, None if fields is None else urlencode(fields).encode(), timeout=60) as response:
            return Form(response.read().decode("utf-8"))

    start = time.monotonic()
    search = request(FINDER)
    search.fields.update({"enterAppForm:searchByRadius": "-1", "enterAppForm:search": "Search Results by List"})
    session.addheaders = [("Referer", FINDER), ("Origin", "https://www.earlyyears.edu.gov.on.ca")]
    page = request(search.action, search.fields)
    while True:
        yield page
        if not page.next:
            return
        if time.monotonic() - start > 21 * 60:
            raise TimeoutError("Ontario phone check exceeded 21 minutes")
        time.sleep(.5)
        page.fields["enterAppForm:_idcl"] = "enterAppForm:nextPage"
        session.addheaders[0] = ("Referer", page.action)
        page = request(page.action, page.fields)


def read_pages(pages):
    rows, seen = [], set()
    last = total = 0
    for i, page in enumerate(pages, 1):
        if i == 1 and page.paging:
            _, last, total = page.paging
        if (page.paging != (i, last, total) or page.next != (i < last)
                or page.headers[-3:] != ["Address", "Phone", "Details"]
                or not page.rows or tuple(page.rows) in seen):
            raise ValueError(f"Unexpected Ontario finder page {i}")
        seen.add(tuple(page.rows))
        rows.extend(page.rows)
    if len(seen) != last or not total or len(rows) != total:
        raise ValueError("Incomplete Ontario finder results")
    return rows


def finder_keys(name, address):
    parts = [v.strip() for v in address.split("|")]
    if len(parts) != 3 or not all(parts):
        return []
    street, city, postal = parts
    # The licence workbook has no unit or direction columns. Only allow an
    # extra explicit suffix on the finder street. Never drop city or postal.
    unit = re.sub(r"\s+(?:unit|suite)\s+#?[a-z0-9][a-z0-9, &/-]*$", "", street, flags=re.I)
    base = re.sub(r"\s+(?:(?:north|south)(?:east|west)?|east|west|nord|sud|est|ouest)$", "", unit, flags=re.I)
    return list(dict.fromkeys(k for line in (street, unit, base)
                              if (k := key(name, f"{line} {city} {postal}"))))


def snapshot(rows, checked):
    # Preserve aliases as a group so one finder row cannot supply two licences.
    records = [(finder_keys(name, address), phone) for name, address, phone in rows]
    counts = Counter(k for keys, _ in records for k in keys)
    phones = [[phone, *keys] for keys, phone in records if keys and PHONE.fullmatch(phone)
              and all(counts[k] == 1 for k in keys)]
    return dict(url=FINDER, terms=TERMS, credit=f"Ontario Ministry of Education, Find Licensed Child Care. © King’s Printer for Ontario, {checked[:4]}.",
                checked_at=checked, listings=len(rows), phones=phones)


def matches(rows, phones):
    index = {}
    for row in rows:
        index.setdefault(key(row["name"], row["address"]), []).append(row)
    for phone, *keys in phones:
        candidates = [r for k in keys for r in index.get(k, [])]
        if len(candidates) == 1 and not candidates[0].get("phone") and PHONE.fullmatch(phone):
            yield candidates[0], phone


def ontario(capture):
    return [r for r in capture["facilities"] if r["source"] == "on"]


def publish(stage, capture):
    folder = stage / "data"
    path = folder / FILE
    supplement = json.loads(path.read_text())
    path.unlink()  # Publish only contacts that match the selected workbook.
    source = next((s for s in capture["sources"] if s["id"] == "on"), None)
    if not source:
        return
    rows = ontario(capture)
    count = 0
    for row, phone in matches(rows, supplement["phones"]):
        row["phone"] = phone
        count += 1
    for row in rows:
        row["official_url"] = FINDER
    date = supplement["checked_at"][:10]
    note = (f"Ontario’s separate public finder supplied {count:,} matching phone numbers for {len(rows):,} listings. "
            f"Checked {date}. We match the name, street, city and postal code to one listing in each source. The finder may add a street direction or unit. " + supplement["credit"])
    if supplement.get("failed_at"):
        note += f" The phone check on {supplement['failed_at'][:10]} failed. Earlier numbers remain in use."
    source.update(phone_credit=supplement["credit"], phone_note=note, phone_checked_at=supplement["checked_at"], phone_url=FINDER,
                  phone_terms=TERMS, phone_matches=count, phone_failed_at=supplement.get("failed_at"))
    save(folder / "ontario-phone-status.json", {
        field: source[field] for field in ("phone_checked_at", "phone_failed_at", "phone_matches", "phone_url")
    })


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2) + "\n")
    temp.replace(path)


def refresh(folder, fetch=collect):
    path = folder / FILE
    previous = json.loads(path.read_text()) if path.exists() else None
    now = datetime.now(timezone.utc)
    if previous and (now - datetime.fromisoformat(previous["checked_at"])).days < 7:
        print("Ontario finder was checked within seven days.")
        return
    try:
        rows = read_pages(fetch())
        result = snapshot(rows, datetime.now(timezone.utc).isoformat())
        active = ontario(json.loads((folder / "latest.json").read_text()))
        count = sum(1 for _ in matches(active, result["phones"]))
        if len(rows) < 4000 or count < .8 * len(active) or (
                previous and len(result["phones"]) < .9 * len(previous["phones"])):
            raise ValueError("Ontario phone coverage fell below review threshold")
    except (OSError, ValueError, KeyError, HTTPException) as exc:
        if not previous:
            raise
        save(path, dict(previous, failed_at=now.isoformat()))
        print(f"::warning::Retaining earlier Ontario phones ({type(exc).__name__}). Check the public finder.")
        return
    save(path, result)
    print(f"Ontario finder matched {count} of {len(active)} active listings.")


if __name__ == "__main__":
    refresh(ROOT / "web/data")
