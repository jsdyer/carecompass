# Newfoundland and Labrador directory review

Reviewed November 28, 2026. The initial validated collection contains 272 named
child-care centres across 67 published address communities. The search includes
all of them; 30 configured communities also have static guides.

## Sources and reuse

- [Provincial explanation of the directory](https://www.gov.nl.ca/education/childcare/registry/)
- [Public list](https://childcare.gov.nl.ca/public/ccr/childcare?apply_table_filters=1&keyword=)
- [Public map](https://childcare.gov.nl.ca/public/ccr/search)
- [Government copyright permission](https://www.gov.nl.ca/disclaimer/)

The government's copyright page permits public and non-government organizations
to use its website information. The collector checks that permission on each run.
This is identified as government copyright permission, not an Open Government
Licence. Every source panel attributes the provincial government. No images,
third-party map tiles, Google Maps scripts or map credentials are collected.

## Inventory and field meanings

The importer reads the public list's displayed total and follows a page-size
choice actually offered by the site. All 272 unique centre IDs must match the
map's `provider_locations` array. Names, street addresses and communities must
agree as well. A final list fetch must reproduce the same inventory. Missing,
duplicate, truncated or changed records fail the refresh before publication.

The other map arrays describe family-home counts by community, family resource
centres and satellite programs. These are different kinds of entries and are
excluded. The provincial finder remains linked for those services.

| Published field | Care Compass interpretation |
| --- | --- |
| Name, street and community | Searchable centre identity and contact location |
| Phone and email | Public centre contact links; individual contact names are discarded |
| Minimum and maximum ages | Exact source wording plus numeric months; Under 3 requires a minimum below 36 months |
| Operating Grant | Yes/no participation in the list; confirm current fees and participation with the centre |
| Map coordinates | Source point only; no inferred address or geocoding |
| Provider ID | Stable provincial profile link and `nl-` record ID |

An Under 3 result does not promise that every age under three is accepted. The
source does not supply separate infant, toddler, preschool or school-age flags.
Those filters remain unavailable for this province. Postal code, total capacity,
opening hours and vacancy fields are unknown in this extract. Individual official
profiles may provide more detail; the collector does not request hundreds of
profiles every day.

No whole-directory edition date is supplied. A successful `checked_at` means the
complete list and map were checked; it does not mean the province updated all
listings that day. The app does not label directory entries as confirmed openings.

## Other jurisdictions reviewed

PEI's [linked early-childhood directory](https://www.princeedwardisland.ca/sites/default/files/publications/eelc_directory_ecd_programs_0.pdf)
states that information was compiled through July 2024. Its
[general website policy](https://www.princeedwardisland.ca/en/information/executive-council-office/website-disclaimer-and-copyright-policy)
also limits copying without permission. No suitable current reusable bulk source
was established in this pass. PEI, Saskatchewan and the territories keep their
official finder links while source availability and reuse terms are reviewed.

No additional API key, paid service or deployment secret is needed for NL.
