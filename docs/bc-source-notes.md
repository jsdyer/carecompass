# British Columbia source check

On November 28, 2026, the B.C. Child Care Map returned 6,121 unique facility records. This is the ministry-funded licensed directory. The checked inventory and counts below describe that capture. Each refresh reads the actual service and vacancy fields again. [Provincial map layer](https://delivery.maps.gov.bc.ca/arcgis/rest/services/mpcm/bcgwpub/MapServer/700) · [Field descriptions](https://delivery.maps.gov.bc.ca/arcgis/rest/services/mcf/ccf/MapServer/1)

## Ages and programs

Both published ArcGIS views (the catalogue layer 700 and the child-care map’s derived layer 1) returned 6,121 records, with 116 positive in at least one of the five service categories. Another 4,699 had all five set to N alongside the program description “None”; 1,306 had all five set to “Unknown”. Both groups have unknown age coverage in Care Compass. “Licensed Group” and “Licensed Family” describe the type of facility. Neither identifies the age groups an individual location accepts.

| Provincial field | Listings marked Y | Interpretation |
| --- | ---: | --- |
| SRVC_UNDER36_IND | 84 | Care for children under 36 months |
| SRVC_30MOS_5YRS_IND | 90 | Province's group-care age band, displayed in the source as “3 Years to Kindergarten” |
| SRVC_LICPRE_IND | 26 | Licensed preschool program |
| SRVC_OOS_KINDER_IND | 30 | Out-of-school care for kindergarten children |
| SRVC_OOS_GR1_AGE12_IND | 32 | Out-of-school care for grade 1 through age 12 |

Preschool-age searches match either the group-care age band or a licensed preschool. Ten facilities in this capture listed licensed preschool alone. A licensed preschool and a full-day group program have different schedules. The two out-of-school flags likewise support the broad school-age filter while the record retains each flag separately. Facility 4875, 1941 Early Learners Montessori, explicitly listed under-36-month and three-years-to-kindergarten care. [Provincial child care licensing regulation, section 2](https://www.bclaws.gov.bc.ca/civix/document/id/complete/statreg/332_2007)

## Vacancy

The provincial renderer uses VACANCY_IND. It identified 85 records as Y, 4,730 as N and 1,306 as Unknown. N means that the map indicates no opening. It does not establish that a provider confirmed it was full. VACANCY_FOR_LICENSE also produces N-prefixed strings for records whose availability is explicitly unknown, so it cannot supply a missing status.

The province labels VACANCY_LAST_UPDATE_DATE as the date its vacancy information was last updated. In this capture all 1,306 unknown records contained the literal word “Unknown” in that field. The other 4,815 records had timestamps from July 31 through November 4, 2026. These dates are distinct from the date Care Compass fetched the directory. [Vacancy legend](https://delivery.maps.gov.bc.ca/arcgis/rest/services/mpcm/bcgwpub/MapServer/700) · [Provincial field descriptions](https://delivery.maps.gov.bc.ca/arcgis/rest/services/mcf/ccf/MapServer/1)

## Published names

The provincial layer supplied `?AQ'AMNIK DAYCARE` for facility 1036 at 7470 Mission Road, Cranbrook. The community’s daycare page gives the same street address and uses **ʔaq̓amnik̓ Daycare** in its heading. That spelling appears on the listing alongside a link to its source. The provincial spelling remains in the downloadable record. The display correction applies only to that facility, locality and source spelling. [ʔaq̓am’s daycare page](https://www2.aqam.net/services/%CA%94aq%CC%93amnik%CC%93-daycare/)

The map also supplies a literal question mark in the name of facility 5776 in Alexis Creek. The Tl'etinqox Government’s daycare page describes the program without giving the facility’s complete formal name. Care Compass retains the published spelling for this record. [Tl'etinqox Government daycare](https://www.tletinqox.ca/daycare)
