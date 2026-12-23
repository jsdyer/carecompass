# Territorial source review

Care Compass imports the public directories for Yukon, the Northwest Territories
and Nunavut. Coverage means listed providers, not a census of every care arrangement
or a promise of available places. Saskatchewan and PEI retain official finder links.

## Yukon

Source: [Find early learning and child care](https://yukon.ca/en/find-child-care).
The reviewed page contains 76 listings in 13 communities and displays
`Last updated: 2026-10-01`. The collector reads all three sections: Whitehorse
centres, Whitehorse family day homes, and other communities. Whitehorse neighbourhoods
are retained as `area` and grouped under the city. The publisher uses an h4 for the
Whistle Bend neighbourhood in the centres section; it is not counted as a provider.

Each listing must have a name, locality, licensed capacity, exact age wording,
address and phone. Only explicitly named age groups create positive filter values.
“Infants and older” does not establish toddler, preschool or school-age acceptance.
Unknowns are never converted to negative service flags. Capacity is authorized
places, not vacancies. Postal-box addresses are labelled mailing addresses.
Published “24 hours” and “Extended-hour care” text is retained without inventing
weekend/overnight schedules. Identifiers derive from community and provider name;
a renamed provider may need to be added again to a visitor's shortlist.

The complete parsed directory is checked again before publication. Missing sections,
changed record layouts, duplicate identities or a newly marked closure require review.

## Northwest Territories

The [GNWT directory](https://gnwt.ca/elcc/licensed-programs) and [terms of use](https://gnwt.ca/terms-use) replaced the earlier site. The December 23, 2026 review found 121 rows but only 95 distinct links across the unfiltered pages. Location searches yielded 112 links. With 86 links shared across the two searches, the combined list contained 121 distinct profiles. Every location matched its reported count. The 121 separate government node IDs included one closed program. The other 120 profiles were marked open, including two without a published program type.

Reconcile all pages twice and inspect the profile between passes. A repeated result must have identical listing fields. Supplemental public program-type filters can fill gaps. Every location and the territory must balance even after removing duplicates. Each profile must have a unique government node ID and match the directory name, community, program type and fee-reduction label. We use the node ID for the new record identifier. Check older shortlist entries manually to avoid moving private notes to a different provider. The new profiles supply a community for the address, and any listed program numbers and email. Personal contact names stay out of the capture. No child-care availability, street address, precise child age or capacity is inferred.

### Earlier source reviewed November 29, 2026

The original [licensed child-care directory](https://www.ece.gov.nt.ca/en/childcare) used a different table and profile layout.
Read every offered page, verify page identity, size and unique provider profiles,
then read public profiles for entries marked `Open`. This status is not a vacancy.
Re-read the entire inventory after collection. The source advertises a government
website migration; a moved or changed directory must pass the same checks.

Only public program names, communities, addresses, telephone numbers, business
email, program types and CCFR participation are imported. Individual contact-name
fields are discarded. Where a family day home publishes no street address or
contact, those fields remain absent. Inspection PDFs are not downloaded to obtain
otherwise unpublished contacts. No map coordinates, ages, capacity, vacancies or
whole-directory edition date are inferred. Inspection-report dates do not date the
provider profile or establish current availability.

The earlier final page repeated Tetlitz Zheh Aboriginal Headstart with the same
profile URL and conflicting CCFR values (`Yes` and `Free for families`). This one
reviewed duplication is counted once, its subsidy value is left unconfirmed, and
the result explains the conflict. Other duplicates, or changes to this pattern,
fail validation. The full raw inventory count and duplicate count remain in source
metadata. Published Drupal aliases are followed on the same official host; one
profile uses `/en/www.shinningstardayhome.ca` as an internal alias.

## Nunavut

Source: [Licensed Child Care Centres](https://www.gov.nu.ca/en/education-and-schools/licensed-child-care-centres).
Four regional contact PDFs contain 55 providers: Kivalliq 11, Kitikmeot 10,
Qikiqtani 15 and Iqaluit 19. Each PDF repeats its table in multiple languages;
the English table is imported once. The three regional files print `04-02-2026`;
Iqaluit prints `06-17-2026`. Because the formats differ, dates are retained exactly
as printed, labelled accordingly, and are not converted into a guessed ISO date.
The successful source-check date is displayed separately.

The Iqaluit PDF text layer corrupts names and emails (for example Butterfly and
Little Lamb). All four rendered English tables were visually checked, and their
contacts are stored in `data/nunavut-reviewed.json` with document URLs, SHA-256
hashes, row counts and review date. The collector requires the official landing
page to link exactly those four editions and downloads each file to verify its
bytes. A new link or changed file stops collection and preserves the prior capture.
It must never merely update the hash to make a failed check pass.

For a new edition:

1. Follow the four links on the official page and download the current PDFs.
2. Render and inspect every English table. Compare every name, public business
   contact and address with the old edition; do not trust extracted text alone.
3. Update the reviewed records, literal edition labels, document URLs, row counts,
   SHA-256 hashes and review date together. Preserve source spellings even if an
   address or postal code appears unusual. Regional tables contain mailing
   addresses; do not plot these as physical child-care locations.
4. Run the full refresh, unit tests, offline build and browser checks. Verify the
   resulting search, provider contacts, community guides and sitemap before release.

Seven-digit phone numbers receive Nunavut's 867 area code for telephone links;
`source_phone` retains the printed value. Explicit area codes such as 431 and 581
are preserved. Age groups are not inferred from names such as Preschool or Infant.
Capacities, operating status, hours and vacancies remain unknown.

## Reuse and operations

All three governments permit non-commercial reproduction with attribution:
[Yukon copyright](https://yukon.ca/en/copyright),
[NWT terms](https://www.gov.nt.ca/terms), and
[Nunavut copyright](https://www.gov.nu.ca/en/copyright).
These permissions are distinct from an open commercial-use licence. Attribution
appears in the app and every community guide; the app remains free and ad-free,
and clearly identifies itself as independent. Commercial redistribution requires
review of those permissions. Nunavut's factual contact transcription is covered by
the publisher's permission, not a replacement licence applied by this repository.

The existing daily collector, manual dispatch, schedule guard, 36-hour freshness
probe, Cloudflare tool ID and private-shortlist storage namespace are unchanged.
No new API keys, hosting services, browser requests to territorial providers or
runtime dependencies are introduced. Transport failures retain the affected source’s complete previous capture and real
check date, log a warning, and publish `check_status: retained` plus the failed
attempt separately. Search and community guides show the retained-data warning.
Schema, permission, changed-PDF and completeness failures still stop publication.
The top-level freshness date is the oldest successful source check, keeping the
existing watchdog sensitive to a source that cannot update. Yukon returned HTTP
403 to GitHub Actions during rollout but could be collected directly from the
review machine; its initial complete capture retains that successful check date.
`python3 scripts/refresh.py --source yt` supports a reviewed recovery without
advancing any other directory’s date. The same validated
capture supplies both search results and generated community pages/sitemap.

The complete initial territorial captures are retained in
`data/initial-territorial-capture.json` with their actual successful check times.
They seed only sources absent from an older capture during the first deployment.
Once a territorial source exists in `web/data/latest.json`, its latest validated
capture takes precedence and the initial file cannot roll it back.
