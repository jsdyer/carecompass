# PEI and Saskatchewan source review — November 29, 2026

The addition brings searchable coverage to all ten provinces and three territories.
Coverage means the reviewed provider categories below, not every care option or
confirmed vacancy. No API key, new repository or Cloudflare service is required.

## Saskatchewan

Source: [Government of Saskatchewan provider finder](https://www.saskatchewan.ca/residents/family-and-social-support/child-care/find-a-child-care-provider-in-my-community).
The complete public HTML contains 1,414 entries. The adapter checks the displayed
total, enclosing document and known categories before saving. It includes 409
centre entries, consolidates one reviewed duplicate, and publishes **408 listings**.
The initial exclusion totals are 933 home/group-home entries and 72 entries without
a confirmed centre category. Counts are calculated on every refresh.

The [copyright terms](https://www.saskatchewan.ca/copyright) permit accurate,
attributed non-commercial reproduction and require individual permission for
identifiable private-citizen information. This free, ad-free centre index therefore
excludes home-provider and unclassified entries before reading their contact fields.
The collector rechecks the permission wording. It includes no government logos.
Commercial reuse would need a separate review of the source terms.

The source supplies public business names, addresses, phone numbers and a few age,
language and operating categories. A missing category is unknown, not false.
Extended hours do not prove overnight care. Only an explicit 24-hour category maps
to overnight. A French category does not imply bilingual service. No map coordinates
are copied: the publisher's separate map array includes misplaced points and is not
joined to listings by a stable provider ID. Care Compass does not load or reuse the
province's Google Maps key. No fees, capacity or vacancies are inferred.

IDs are hashes of provider name and care address, not claimed to be licence numbers.
Addresses retain the source wording. Postal-code typos are not silently repaired.
A parenthetical mailing address does not override the care community. The two
H.O.P. Early Learning Center entries share a name and land description but differ
in telephone number. They produce one listing with both numbers and an explanation;
its community remains unknown. An unreviewed duplicate stops collection.

## Prince Edward Island

Source: [PEI Early Learning and Child Care Registry public search](https://peichildcareregistry.com/search.php),
linked by the [provincial registry page](https://www.princeedwardisland.ca/en/information/education-and-early-years/pei-early-learning-and-child-care-registry).
The browser review covered all **13 pages / 130 entries** on November 29, 2026.
Excluding 16 family-home entries gives **114 centre profiles** with unique profile
IDs. The published index includes centre name, category, business address and
telephone, age labels, operating hours and a direct official profile link.
Three malformed telephone numbers are omitted from call links and flagged for
checking on the official profile. Family homes remain available in the registry.

The [registry privacy policy](https://peichildcareregistry.com/privacy.php) explains
its publication of centre contact information. It is **not an open-data licence**.
The PEI Open Data portal search found subsidy aggregates, not a reusable current
provider feed. The government's linked PDF is a July 2024 directory and is not
presented as a 2026 edition here.

Reuse basis: this is an independently arranged index of elementary public business
facts, not a reproduction of the registry's protected text, design or compilation.
[ISED's copyright guidance](https://ised-isde.canada.ca/site/ised/en/about-copyright)
distinguishes facts from their protected expression. This limited factual scope is
the implementation's basis; it is not a claim that the publisher granted a licence.
No provider narratives, images, staff names, email addresses, private home entries,
account records, waiting lists or children’s information are copied. The source
attribution and direct links remain visible. Structured data deliberately omits a
licence URL rather than mislabelling the privacy policy as a data licence.

The public browser search loads without an account; scripted HTTP downloads returned
403. No challenge was solved or bypassed and no private API or registry account was
used. Consequently **PEI is a dated manual capture**, not a daily source refresh.
`data/pei-reviewed.json` stores the reviewed facts and original review timestamp.
The adapter checks its schema, pagination accounting, unique IDs, categories and
age vocabulary. Reading that file during a build never advances its review date.
The minimal captured facts were checked against the browser extraction: 114 rows,
18,768 JavaScript string units, FNV-1a 2386181450 for the compact row array.

Under 3 means the profile explicitly lists under two or two years. The source does
not supply separate infant/toddler definitions. Part time does not establish a
part-day program; alternate hours do not establish an overnight schedule. No age,
fee, capacity or vacancy is inferred from a marketing description or program name.

## Refresh and verification

- Saskatchewan: run `python3 scripts/refresh.py --source sk`. The ordinary daily
  workflow also refreshes it. Schema/permission/completeness failures stop publication;
  transport failures retain a complete prior capture with its original date.
- PEI: open the public search, leave filters empty and review each offered page
  through the final page without a Next link. Record page sizes and excluded home
  count. Copy only the eight documented factual columns for centre listings; take
  IDs from official profile links (some centres do not show an Apply button).
  Preserve source spelling and missing values. Replace `data/pei-reviewed.json`
  only after all pages and unique IDs reconcile, and set `reviewed_at` to the
  actual completed browser review time. Run `python3 scripts/refresh.py --source pe`.
- Run Python and Node tests, build, inspect the new counts/guide dates and publish.
  CI exercises the app in Chromium, including PEI/Saskatchewan filters, saved
  shortlists, mobile layout and JavaScript-disabled guides.
- The small status file retains overall `checked_at` as the oldest check across
  every source. `automated_checked_at` covers automated sources, including retained
  territorial captures. `reviewed_sources.pe` reports the PEI browser date. The hub
  monitors these separately at 36 hours and 14 days respectively. An overdue PEI
  review produces an alert; the watchdog cannot perform that browser review.

Fifty configured community guides (20 PEI, 30 Saskatchewan) are built from these
same records and included in the child sitemap. Search accepts other communities
and arbitrary provider/address input. The hub field note and moving topic link to
these guides. Existing IDs, Pages workflow, guard and GitHub App access remain.
