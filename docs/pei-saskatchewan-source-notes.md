# PEI and Saskatchewan source review — December 16, 2026

The addition brings searchable coverage to all ten provinces and three territories.
Coverage means the reviewed provider categories below, not every care option or
confirmed vacancy. No API key, new repository or Cloudflare service is required.

## Saskatchewan

The [Government of Saskatchewan finder](https://www.saskatchewan.ca/residents/family-and-social-support/child-care/find-a-child-care-provider-in-my-community)
now loads its results after the page opens. The
[copyright terms](https://www.saskatchewan.ca/copyright) permit accurate,
attributed non-commercial reproduction and require individual permission for
identifiable private-citizen information. Care Compass checks this language
before reading the registry. It publishes a centre index and excludes homes,
unclassified providers, coordinates, personal contact fields and government artwork.

### Verifying the new search

For the December 2026 change, the public site showed 1,373 entries, split into
933 homes and 440 centres. Selecting **Centre** and following **Next** through
22 pages gave 440 distinct registry IDs and 440 distinct name and address pairs.
The collector independently reached the same totals. Future checks use the
counts reported by the source on each run.

1. Confirm the reviewed child-care page, provider collection, public application
   settings and reproduction terms. Use the anonymous search header provided by
   that page in memory only. Send requests only to the same provincial search.
2. Read counts and filter options for the whole registry without requesting
   provider rows. Confirm that the home and centre counts add up to the total.
3. Request the centre filter by its published value. Check every page against
   the same counts, page length and cursors. Reject a conflicting provider type,
   a new service or age category, any duplicate ID or any duplicate centre
   identity. Recheck the first page and totals at the end.
4. Keep only explicitly identified centres. The public age labels distinguish
   infants, toddlers, preschool and school age. Under 3 includes explicit
   infant and toddler listings. An absent label means unknown. Extended hours
   alone do not establish overnight care. No vacancy or capacity is inferred.

The initial HTML directory had 409 centre entries and one reviewed duplicate.
Its two H.O.P. Early Learning Center entries shared a land description and had
different numbers. That older format still has a dedicated parser. The new
search does not automatically merge duplicates.

### Shortlists and earlier phones

IDs use the same provider name and care address hash as the original tool.
The first registry comparison preserved 393 of the previous 408 keys. The
other 15 keys were absent and 47 were new. A change in spelling or a move can
change the key. These differences do not establish closures or openings.

The new public results did not display phone links. The collector ignores
unrendered contact fields. It may retain a phone that was previously public
only for the same unique ID, exact name, full numbered street address and
community. The number must be a single validly formatted North American
number. The first comparison kept 328 such earlier numbers. Mailing addresses,
ambiguous matches and changed contact identities do not qualify. The listing
carries a note and the original check date. Later directory checks preserve
that date. If the earlier date or number is lost it cannot be inferred from the
current check. Confirm contact details before relying on them.

## Prince Edward Island

Source: [PEI Early Learning and Child Care Registry public search](https://peichildcareregistry.com/search.php),
linked by the [provincial registry page](https://www.princeedwardisland.ca/en/information/education-and-early-years/pei-early-learning-and-child-care-registry).
The December 16 browser review (December 17 UTC) covered all **14 pages and
131 entries**. The first 13 pages had ten results each. The last had one.
Excluding 16 family homes left **115 centre profiles** with unique IDs.
The 114 November 29 entries matched across all eight published fields.
One additional centre appeared in Scotchfort. The published index includes centre name, category, business address and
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
The compact array of 115 rows matched the browser extraction at 18,924
JavaScript string units and FNV-1a 2748201234.

Under 3 means the profile explicitly lists under two or two years. The source does
not supply separate infant/toddler definitions. Part time does not establish a
part-day program; alternate hours do not establish an overnight schedule. No age,
fee, capacity or vacancy is inferred from a marketing description or program name.

## Refresh and verification

- Run `python3 scripts/refresh.py --source sk` for Saskatchewan. The ordinary
  daily workflow also refreshes it. Transport failures and a centre total below
  the configured minimum retain the earlier verified capture with its original
  date. Unknown layouts, changed terms and inconsistent or partial pages stop
  publication. Compare the logged count with the **Centre** filter on the
  public site before investigating any mismatch. Never reduce the floor to
  force a smaller capture through.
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
