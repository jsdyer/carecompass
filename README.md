# Care Compass

[Use Care Compass](https://coolcode.ca/carecompass/) to look for child care near a community, street or postal code. The directory includes Alberta, British Columbia, Manitoba, New Brunswick, Nova Scotia, Ontario and Québec. The official-directory links cover all ten provinces and three territories.

<!-- coolcode:guide -->
Start with a community, a postal code or a provider name. Open a community guide to see the published services near you. Save providers and contact notes privately on this device. A blank search opens on the search controls.

British Columbia’s map covers licensed facilities receiving ministry funding. Its dated vacancy indicators come from that map. Ontario lists active centres and home child-care agency offices. Alberta lists programs in its quarterly publication. Québec lists operating CPEs and garderies by contact location. Manitoba lists licensed, open centres, nursery schools and family or group homes, with the provider’s public contact details. Hidden locations remain limited to the published postal prefix. New Brunswick publishes language of service and licensed age-group capacities. Nova Scotia publishes licensed ages and program details. Published capacity describes authorized places. Call a provider to check openings and fees.

Communities and postal codes use the addresses in each source. Some official records contain only a locality or the address of an agency. Use the provincial finder for the most recent information. Map points appear only where supplied. Search stays in the browser. Opening the map requests map tiles from OpenStreetMap.
<!-- /coolcode:guide -->

## Sources and date meanings

- [BC Child Care Map](https://catalogue.data.gov.bc.ca/dataset/child-care-map-data): official [ArcGIS layer 700](https://delivery.maps.gov.bc.ca/arcgis/rest/services/mpcm/bcgwpub/MapServer/700). Enumerates every object ID, fetches batches and validates exact ID/count coverage. Facility IDs are preserved. BC advertises daily updates; a whole-layer edition date is not supplied, so it is shown as unknown. Vacancy dates are provider-reported and remain separate.
- [NS Child Care Directory, 3j9v-yimg](https://data.novascotia.ca/Education-Early-Childhood/Child-Care-Directory/3j9v-yimg): counts and paginates all rows ordered by facility identifier. Its metadata’s Usage Considerations supplies the coverage date; `rowsUpdatedAt` supplies the source publication date. At initial capture: current as June 30, 2026, published September 1, 2026. The collector reads these fields on every run, not a hardcoded edition.
- [New Brunswick licensed early learning and childcare facilities](https://gnb.socrata.com/d/q6ky-jc7a) and [licensed sites](https://gnb.socrata.com/d/46xa-wxhc): the directory counts one record per facility licence, including licences with multiple entries in the sites directory. The facilities publication supplies licensed capacity by age and language of service. The sites publication provides additional location and contact fields for a single matching licence, operator, facility name and published street address. A locality-only address stays locality-only in the app. Consult the [provincial finder](https://www.nbed.nb.ca/ParentPortal/Content/Search/Elc/) for individual sites.
- [Manitoba Child Care Search](https://childcaresearch.gov.mb.ca/), [OpenMB Information and Data Use License](https://www.gov.mb.ca/asset_library/en/legal/OpenMB-Information-Data-Use-Licence.pdf). The collector follows every page of the public finder and validates the total and unique facility IDs. Only open listings are included. Provider choices to hide names and locations are applied before data is saved. Hidden street addresses, locality names, full postal codes and coordinates are discarded. Its age groups are infant (0–2), nursery or preschool (2–6), and school age (6–12). Under-three filtering includes explicit infant listings. General profile modification dates do not establish vacancy dates. The app links each provider to the official profile for current opening information. Age-group capacity limits can overlap, so the app leaves total capacity unknown. Contains information from the Government of Manitoba, licensed under the OpenMB Information and Data Use License (Manitoba.ca/OpenMB).
- [Ontario licensed child care facilities](https://data.ontario.ca/dataset/licensed-child-care-facilities-in-ontario), [Open Government Licence – Ontario](https://www.ontario.ca/page/open-government-licence-ontario). The collector uses the latest dated monthly workbook and selects active licences. Home child-care agencies have office addresses. The workbook supplies language and program options. It omits telephone numbers, coordinates, capacity and vacancies.
- [Alberta Child Care Information](https://open.alberta.ca/opendata/childcareinformation), [Open Government Licence – Alberta](https://open.alberta.ca/licence). The quarterly CSV repeats program information across inspection rows. The directory groups those rows by the province’s program identifier. The release period is displayed separately from its publication date. A home-based program can identify an agency. No home addresses or map points are inferred.
- [Québec operating CPEs and garderies](https://www.donneesquebec.ca/recherche/dataset/liste-des-centres-de-la-petite-enfance-cpe-et-des-garderies-en-fonction), Québec Ministère de la Famille, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Care Compass normalizes the monthly CSV and groups rows sharing a provider name, municipality and full address. The file includes places licensed for infants under 18 months. Where multiple rows share one contact location, its total capacity is unknown. Recognized family child-care homes and their coordinating offices are outside this file.
- BC information is used under the [Open Government Licence – BC](https://www2.gov.bc.ca/gov/content/data/open-data/open-government-licence-bc); NS information under the [Open Government Licence – Nova Scotia](https://novascotia.ca/opendata/licence.asp). See the New Brunswick Open Government Licence in the provincial source details. The provincial governments do not endorse this tool. Leaflet 1.9.4 is vendored with its BSD licence; map tiles © OpenStreetMap contributors.

`web/data/latest.json` has `schema`, `checked_at`, `record_count`, complete `sources` metadata and `facilities`. `checked_at` means a successful full source check. It is not a new directory edition or live vacancy observation. The small `web/data/status.json` is for operational monitoring.

See the [B.C. source field audit](docs/bc-source-notes.md) for the exact service and vacancy fields, missing-data counts, and the source of the Cranbrook provider’s spelling. Optional missing fields stay null. NS infant/toddler flags map to under-three search; its exact textual age range is also displayed. Locations are taken from each source, never geocoded from guessed addresses.

## Expand or customize

1. Edit `web/config.json`: `default_province`, `page_size`, source names, metadata URLs and coverage descriptions are documented there. Each enabled source has a reviewed collector and a public reuse licence. For other jurisdictions, maintain a government link in `official_directories` until a reusable source has been verified. Add a community to its region in `community_guides` to publish a static profile at the next build. Use the locality printed in the provincial file. Capitalization, punctuation and an appended province abbreviation are normalized. Empty communities are omitted. The full search continues to include providers beyond the featured localities.
2. To add a jurisdiction, write and test a reviewed adapter in `scripts/refresh.py`, then add its source entry to the configuration. Map its ages/operating patterns explicitly; never invent vacancy information. Set its province name and describe its coverage in the configuration. Unknown adapters fail the collection rather than silently disappearing.
3. Run `python3 scripts/refresh.py`, inspect each source count/date and the normalized data, then run the checks below. A failed or incomplete refresh leaves the previous publication and its check date intact.
4. Publish a main-branch build through GitHub Pages (source: GitHub Actions). Changes are copied to `dist/`; no CNAME is used. The content-versioned asset graph prevents a returning browser from loading the previous app or capture with the new HTML.

The offline build generates the community directory, individual guides, telephone listings and child sitemap from the very same capture as the search tool. City counts follow the province’s address locality, which can differ from a municipality or metro boundary. Age and schedule counts require explicit positive source fields. The November 2026 expansion preserves Nova Scotia’s separate infant and toddler flags on newly collected editions. Earlier saved editions retain their original combined group.

Every validated capture is retained in Git history. Visitors can download a public directory JSON and reopen it later; the displayed coverage/check dates and counts follow that file. Exported shortlist CSV contains the visitor’s private notes; it is separate from directory JSON.

## Development and checks

```sh
node --test tests/*.test.mjs
python3 -m unittest discover -s tests -v
python3 scripts/build.py
python3 -m http.server --directory dist 8000
# Browser test (CI uses Ubuntu's installed Chrome):
python3 -m pip install -r tests/browser-requirements.txt
CHROMIUM_PATH=/usr/bin/google-chrome python3 tests/browser_smoke.py
```

The ordinary build is offline and uses the committed validated capture. Collection uses Python’s standard library. Tests cover full-source completeness, unknown flags and dates, filters, private shortlist persistence, safe URLs/CSV, older capture loading, responsive layout and content versions.

## Refresh operations

`.github/workflows/pages.yml` runs at **09:17 UTC daily**, on main changes and on manual dispatch. Collection step: **Refresh complete child-care directories**. The collector verifies the publishers’ reuse licences and checks each source before publishing. If a source fails those checks, the previously published capture remains available. The schedule guard explicitly includes `pages.yml` and itself. The hub watchdog monitors `https://coolcode.ca/carecompass/data/status.json` using `checked_at` with a 36-hour tolerance. The `record_count` field counts published listings across sources. No dispatch input or API secret is required.

Follow the [CoolCode tool lifecycle](https://github.com/jsdyer/jsdyer.github.io/blob/main/docs/tool-lifecycle.md) for catalogue, guide, sitemap, audit, Worker ID and watchdog integration.
