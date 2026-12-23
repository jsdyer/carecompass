#!/usr/bin/env python3
"""Collect complete directories, retaining dated captures on transport failures."""
from datetime import datetime, timezone
from pathlib import Path
from inventory import check_inventory
import json, re, urllib.request, urllib.parse, urllib.error, time
ROOT = Path(__file__).resolve().parents[1]

def get(url, params=None):
    from territories import SourceUnavailable
    bc_query = url == 'https://delivery.maps.gov.bc.ca/arcgis/rest/services/mpcm/bcgwpub/MapServer/700/query'
    if params: url += '?' + urllib.parse.urlencode(params)
    req=urllib.request.Request(url, headers={'User-Agent':'CoolCode CareCompass/1.0 (+https://coolcode.ca/carecompass/)'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                raw = response.read(25_000_001)
            if len(raw)>25_000_000: raise ValueError('Source exceeds response budget')
            result=json.loads(raw)
            if not isinstance(result,dict) or 'error' not in result:
                return result
            # ArcGIS can report server failure inside an HTTP 200 response.
            error = result['error']
            code = error.get('code') if isinstance(error, dict) else None
            if not bc_query or code not in (429, 500, 502, 503, 504):
                raise ValueError('Source returned an API error')
            if attempt == 2:
                raise SourceUnavailable(f'BC ArcGIS query returned API error {code} after three attempts')
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(2 ** (attempt + 1))

def flag(v):
    return True if str(v).lower() in ('y','yes','true') else False if str(v).lower() in ('n','no','false') else None

def clean(v):
    return re.sub(r'\s+',' ',re.sub(r'<[^>]*>','',str(v or ''))).strip()

def url(v):
    v=clean(v)
    return v if urllib.parse.urlsplit(v).scheme in ('https','http') else ''

def coordinates(lon,lat):
    try:
        lon,lat=float(lon),float(lat)
        if -141<lon<-52 and 41<lat<70:return [lon,lat]
    except (ValueError,TypeError):pass
    return None

def bc_any_flag(values):
    """Combine overlapping source categories without turning unknown into false."""
    if True in values:
        return True
    return False if all(value is False for value in values) else None


def bc_vacancy_date(value):
    """The feed uses YYYYMMDDhhmmss+00:00 and a literal Unknown sentinel."""
    value = clean(value)
    if re.fullmatch(r'\d{14}(?:[+-]\d{2}:?\d{2}|Z)?', value):
        pattern = '%Y%m%d%H%M%S%z' if len(value) > 14 else '%Y%m%d%H%M%S'
    elif re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        pattern = '%Y-%m-%d'
    else:
        return None
    try:
        return datetime.strptime(value, pattern).date().isoformat()
    except ValueError:
        return None


def bc(row):
    services = {
        key: flag(row.get(field)) for key, field in {
            'under36': 'SRVC_UNDER36_IND', 'group_preschool': 'SRVC_30MOS_5YRS_IND',
            'preschool': 'SRVC_LICPRE_IND', 'school_kindergarten': 'SRVC_OOS_KINDER_IND',
            'school_grades': 'SRVC_OOS_GR1_AGE12_IND',
        }.items()
    }
    # BC uses all-N defaults even where it supplies no program information.
    if not any(services.values()) and clean(row.get('DESC_PROGRAMS_PROVIDED')).casefold() in ('', 'none', 'unknown'):
        services = dict.fromkeys(services)
    ages = {
        'under36': services['under36'],
        'preschool': bc_any_flag([services['group_preschool'], services['preschool']]),
        'school': bc_any_flag([services['school_kindergarten'], services['school_grades']]),
    }
    operating = {
        key: flag(row.get(field)) for key, field in {
            'weekday': 'OP_WEEKDAY_IND', 'weekend': 'OP_WEEKEND_IND',
            'overnight': 'OP_OVERNIGHT_IND', 'early': 'OP_EXT_WEEKDAY_BEFORE6AM_IND',
            'late': 'OP_EXT_WEEKDAY_AFTER7PM_IND',
        }.items()
    }
    if not any(operating.values()) and clean(row.get('DESC_HOURS_OF_OPERATION')).casefold() in ('', 'no opening hours', 'unknown'):
        operating = dict.fromkeys(operating)
    vacancy = flag(row.get('VACANCY_IND'))
    languages = clean(row.get('DESC_ADDITIONAL_LANGUAGES'))
    record = {
        'id': 'bc-' + str(row['FACILITY_ID']), 'province': 'BC', 'source': 'bc',
        'name': clean(row['OCCUPANT_NAME']), 'type': clean(row.get('SERVICE_TYPE_DESC')),
        'address': clean(row.get('DESC_FULL_ADDRESS')), 'city': clean(row.get('LOCALITY')),
        'postal': clean(row.get('POSTAL_CODE')), 'phone': clean(row.get('CONTACT_PHONE')),
        'email': clean(row.get('CONTACT_EMAIL')), 'website': url(row.get('WEBSITE_URL')),
        'inspection_url': url(row.get('HA_FAC_INSPEC_RPTS_URL')), 'inspection_dates': [],
        'coordinates': coordinates(row.get('LONGITUDE'), row.get('LATITUDE')),
        'ages': ages, 'programs': {
            'preschool': services['preschool'], 'full_day': None, 'part_day': None,
            'school': ages['school'], 'school_kindergarten': services['school_kindergarten'],
            'school_grades': services['school_grades'],
        },
        'operating': operating,
        'hours': clean(row.get('DESC_HOURS_OF_OPERATION')) if any(operating.values()) else 'Not supplied',
        'languages': '' if languages.casefold() in ('none', 'unknown') else languages,
        'vacancy': vacancy,
        'vacancy_updated': bc_vacancy_date(row.get('VACANCY_LAST_UPDATE_DATE')) if vacancy is not None else None,
        'vacancy_by_age': {
            key: flag(row.get(field)) for key, field in {
                'under36': 'VACANCY_SRVC_UNDER36_IND', 'preschool': 'VACANCY_SRVC_30MOS_5YRS_IND',
                'licensed_preschool': 'VACANCY_SRVC_LICPRE_IND', 'school': 'VACANCY_SRVC_OOS_GR1_AGE12_IND',
            }.items()
        },
        'capacity': None,
    }
    # Community spelling and identity verified against its own facility page.
    if (record['id'] == 'bc-1036' and record['name'] == "?AQ'AMNIK DAYCARE"
            and record['city'].casefold() == 'cranbrook'):
        record['source_name'] = row['OCCUPANT_NAME']
        record['name'] = 'ʔaq̓amnik̓ Daycare'
        record['name_source_url'] = 'https://www2.aqam.net/services/%CA%94aq%CC%93amnik%CC%93-daycare/'
    return record


def combined_under_three(row):
    flags = [flag(row.get(key)) for key in ("age_infant", "age_toddler")]
    if True in flags:
        return True
    return False if all(value is False for value in flags) else None


def ns(row):
    point=row.get('georeference',{}).get('coordinates',[])
    return {'id':'ns-'+row['facility_identifier'],'province':'NS','name':clean(row['facility_name']),'type':clean(row.get('facility_type')),'address':', '.join(filter(None,[clean(row.get('address')),clean(row.get('city')),clean(row.get('postal'))])),'city':clean(row.get('city')),'postal':clean(row.get('postal')),'phone':clean(row.get('phone')),'email':'','website':'','inspection_url':'https://nsbr-online-services.gov.ns.ca/DCSOnline/ECDS/loadSearchPage.action','coordinates':coordinates(*point) if len(point)==2 else None,'ages':{'infant':flag(row.get('age_infant')),'toddler':flag(row.get('age_toddler')),'under36':combined_under_three(row),'preschool':flag(row.get('age_preschool')),'school':flag(row.get('age_school_age'))},'age_range':clean(row.get('age_range')),'programs':{k:flag(row.get(f)) for k,f in {'full_day':'prog_full_day','part_day':'prog_part_day','school':'prog_school_age'}.items()},'operating':{k:None for k in ['weekday','weekend','overnight','early','late']},'hours':'Not supplied','languages':'','vacancy':None,'vacancy_updated':None,'vacancy_by_age':{},'capacity':int(row['total_licence_capacity']) if row.get('total_licence_capacity','').isdigit() else None,'inspection_dates':[{'type':label,'date':row[k]} for k,label in [('annual_inspection','Annual'),('annual_unannounced_inspection','Unannounced')] if row.get(k)],'source':'ns'}

def licensed_capacity(row, key):
    value = row.get(key)
    if value is None or value == '':
        return None
    if not re.fullmatch(r'[0-9]+', str(value)):
        raise ValueError('Invalid NB licensed capacity: ' + key)
    return int(value)


def nb(row, sites):
    licence = clean(row.get('license_number'))
    if not licence.isdigit():
        raise ValueError('Invalid NB licence number')
    name = clean(row['facility_name'])
    street_and_city = clean(row.get('facility_address_1'))
    street, separator, locality = street_and_city.partition(',')
    # The second address component can include a county following the locality.
    city = locality.split(',')[0].strip()
    postal = clean(row.get('facility_address_3'))
    address = ', '.join(filter(None, [street_and_city.strip(', '), clean(row.get('facility_address_2')), postal]))
    site = {}
    if street and separator and len(sites) == 1:
        candidate = sites[0]
        def address_key(value):
            return re.sub(r'[^\w]+', '', clean(value).casefold())
        operator = clean(row.get('operator_id'))
        if (operator and operator == clean(candidate.get('operator_id'))
                and name.casefold() == clean(candidate.get('facility_name')).casefold()
                and address_key(address) == address_key(candidate.get('civic_address'))):
            site = candidate

    capacity_by_age = {
        'infant': licensed_capacity(row, 'max_number_of_infants'),
        'preschool': licensed_capacity(row, 'max_number_of_preschool_aged'),
        'school': licensed_capacity(row, 'max_number_of_school_age'),
    }
    ages = {key: (n > 0 if n is not None else None) for key, n in capacity_by_age.items()}
    # An infant place qualifies; the preschool capacity doesn't identify toddlers.
    ages['under36'] = True if ages['infant'] else None
    return {
        'id': 'nb-' + licence, 'province': 'NB', 'source': 'nb',
        'name': name, 'type': clean(row.get('facility_type')),
        'address': address, 'city': city, 'postal': postal,
        'phone': clean(site.get('facility_phone')), 'email': clean(site.get('facility_email')),
        'website': '', 'inspection_url': '', 'inspection_dates': [],
        'coordinates': coordinates(site.get('longitude'), site.get('latitude')),
        'languages': clean(row.get('language_of_service')),
        'capacity': licensed_capacity(row, 'max_number_of_children'), 'capacity_by_age': capacity_by_age,
        'ages': ages, 'programs': {}, 'hours': 'Not supplied', 'operating': {},
        'vacancy': None, 'vacancy_updated': None, 'vacancy_by_age': {},
    }


def socrata_metadata(metadata_url, licence_id):
    meta = get(metadata_url)
    if meta.get('licenseId') != licence_id:
        raise ValueError('Unrecognized reuse licence at ' + metadata_url)
    return meta


def nb_source_rows(endpoint, metadata_url, minimum):
    # Snapshot metadata before and after paging so the join uses identified editions.
    stamp = socrata_metadata(metadata_url, 'NBOGL')['rowsUpdatedAt']
    count = int(get(endpoint, {'$select': 'count(*)'})[0]['count'])
    if count < minimum:
        raise ValueError('Incomplete NB source inventory')
    rows = []
    for offset in range(0, count, 1000):
        rows.extend(get(endpoint, {'$select': '*, :id as portal_row_id', '$order': ':id',
                                   '$limit': 1000, '$offset': offset}))
    ids = {r.get('portal_row_id') for r in rows}
    if len(rows) != count or len(ids) != count or None in ids or '' in ids:
        raise ValueError('Incomplete or overlapping NB source pages')
    if socrata_metadata(metadata_url, 'NBOGL')['rowsUpdatedAt'] != stamp:
        raise ValueError('NB directory changed during collection')
    return rows, datetime.fromtimestamp(stamp, timezone.utc).isoformat()


def collect_nb(source):
    facilities, updated = nb_source_rows(source['endpoint'], source['metadata'], source['minimum_records'])
    site_rows, sites_updated = nb_source_rows(source['sites_endpoint'], source['sites_metadata'], source['minimum_site_records'])
    sites = {}
    for site in site_rows:
        licence = clean(site.get('licence_number'))
        if not licence.isdigit():
            raise ValueError('Invalid NB site licence')
        sites.setdefault(licence, []).append(site)
    records = [nb(r, sites.get(clean(r.get('license_number')), [])) for r in facilities]
    detail = {**source, 'record_count': len(records), 'source_updated': updated, 'coverage_date': None,
              'sites_record_count': len(site_rows), 'sites_source_updated': sites_updated}
    return records, detail


def bc_arcgis(endpoint):
    ids=get(endpoint,{'where':'1=1','returnIdsOnly':'true','f':'json'})['objectIds']
    if not ids or len(ids)!=len(set(ids)):raise ValueError('BC ID inventory invalid')
    rows=[]
    for start in range(0,len(ids),300):
        data=get(endpoint,{'objectIds':','.join(map(str,ids[start:start+300])),'outFields':'*','returnGeometry':'false','f':'json'})
        if data.get('exceededTransferLimit'):raise ValueError('BC source truncated')
        rows += [f['attributes'] for f in data['features']]
    if {r['SEQUENCE_ID'] for r in rows}!=set(ids) or len(rows)!=len(ids):raise ValueError('Incomplete BC collection')
    return rows


BC_LAYER = 'WHSE_IMAGERY_AND_BASE_MAPS.GSR_CHILD_CARE_PROVIDERS_SVW'
BC_FIELDS = set("""
    SEQUENCE_ID FACILITY_ID OCCUPANT_NAME SERVICE_TYPE_DESC DESC_FULL_ADDRESS LOCALITY
    POSTAL_CODE CONTACT_PHONE CONTACT_EMAIL WEBSITE_URL HA_FAC_INSPEC_RPTS_URL LONGITUDE
    LATITUDE DESC_ADDITIONAL_LANGUAGES DESC_HOURS_OF_OPERATION DESC_PROGRAMS_PROVIDED
    OP_WEEKDAY_IND OP_WEEKEND_IND OP_OVERNIGHT_IND OP_EXT_WEEKDAY_BEFORE6AM_IND
    OP_EXT_WEEKDAY_AFTER7PM_IND SRVC_UNDER36_IND SRVC_30MOS_5YRS_IND SRVC_LICPRE_IND
    SRVC_OOS_KINDER_IND SRVC_OOS_GR1_AGE12_IND VACANCY_IND VACANCY_LAST_UPDATE_DATE
    VACANCY_SRVC_UNDER36_IND VACANCY_SRVC_30MOS_5YRS_IND VACANCY_SRVC_LICPRE_IND
    VACANCY_SRVC_OOS_GR1_AGE12_IND
""".split())


def check_bc_rows(rows):
    """Apply the same schema and facility identities to both delivery channels."""
    seen = set()
    flags = [key for key in BC_FIELDS if key.endswith('_IND')]
    for row in rows:
        if not BC_FIELDS.issubset(row):
            raise ValueError('BC child care source is missing mapped fields')
        identifier = str(row['FACILITY_ID'])
        if not re.fullmatch(r'[0-9]+', identifier) or identifier in seen:
            raise ValueError('Missing, invalid or repeated BC facility ID')
        seen.add(identifier)
        for key in flags:
            value = row[key]
            if flag(value) is None and value not in (None, '', 'Unknown'):
                raise ValueError('Unrecognized BC indicator: ' + key)
        stamp = row['VACANCY_LAST_UPDATE_DATE']
        if stamp not in (None, '', 'Unknown') and bc_vacancy_date(stamp) is None:
            raise ValueError('Unrecognized BC vacancy date')


def bc_openmaps():
    data = get('https://openmaps.gov.bc.ca/geo/pub/ows', {
        'service': 'WFS', 'request': 'GetFeature', 'version': '2.0.0',
        'typeNames': 'pub:' + BC_LAYER, 'outputFormat': 'application/json', 'count': 7000,
    })
    features = data['features']
    if (data.get('type') != 'FeatureCollection' or not features
            or any(data.get(k) != len(features) for k in ('numberMatched', 'numberReturned', 'totalFeatures'))):
        raise ValueError('Incomplete BC OpenMaps inventory')
    rows = []
    seen = set()
    for feature in features:
        row = feature['properties']
        if (feature.get('type') != 'Feature' or not feature['id'].startswith(BC_LAYER + '.')
                or not BC_FIELDS.issubset(row) or not clean(row['FACILITY_ID'])
                or not isinstance(row['SEQUENCE_ID'], int) or row['SEQUENCE_ID'] in seen):
            raise ValueError('Invalid BC OpenMaps feature')
        seen.add(row['SEQUENCE_ID'])
        rows.append(row)
    return sorted(rows, key=lambda row: row['SEQUENCE_ID'])


def collect_one(source):
    if source['id']=='bc':
        catalogue = get(source['licence_metadata']).get('result', {})
        if (catalogue.get('license_id') != '2'
                or catalogue.get('license_title') != 'Open Government Licence - British Columbia'):
            raise ValueError('Unrecognized BC reuse licence')
        from territories import SourceUnavailable
        delivery = 'arcgis'
        try:
            rows = bc_arcgis(source['endpoint'])
        except (SourceUnavailable, urllib.error.URLError, TimeoutError):
            # Read a whole replacement inventory. Never combine partial pages.
            print('BC ArcGIS unavailable. Checking the same provincial layer via OpenMaps.', flush=True)
            rows = bc_openmaps()
            delivery = 'openmaps_wfs'
        check_bc_rows(rows)
        normalized=[bc(r) for r in rows]
        detail={**source,'record_count':len(rows),'source_updated':None,'coverage_date':None,
                'collection_method':delivery}
    elif source['id']=='ns':
        endpoint = source['endpoint']
        meta = socrata_metadata(source['metadata'], 'OGL_NOVA_SCOTIA')
        required = {'facility_identifier', 'facility_name', 'facility_type', 'age_infant', 'age_toddler',
                    'age_preschool', 'age_school_age', 'prog_full_day', 'prog_part_day', 'prog_school_age',
                    'annual_inspection', 'annual_unannounced_inspection', 'age_range', 'phone', 'address',
                    'city', 'postal', 'total_licence_capacity', 'georeference'}
        columns = [c['fieldName'] for c in meta['columns']]
        if len(set(columns)) != len(columns) or not required.issubset(columns):
            raise ValueError('NS child care directory columns changed')
        count = int(get(endpoint, {'$select':'count(*)'})[0]['count'])
        rows=[]
        for start in range(0,count,1000):rows+=get(endpoint,{'$limit':1000,'$offset':start,'$order':'facility_identifier'})
        if len(rows)!=count:raise ValueError('Incomplete NS collection')
        if socrata_metadata(source['metadata'], 'OGL_NOVA_SCOTIA')['rowsUpdatedAt'] != meta['rowsUpdatedAt']:
            raise ValueError('NS directory changed during collection')
        for row in rows:
            if not re.fullmatch(r'[0-9]+', row.get('facility_identifier') or ''):
                raise ValueError('Invalid NS facility ID')
            if row.get('total_licence_capacity') and not row['total_licence_capacity'].isdigit():
                raise ValueError('Invalid NS licensed capacity')
            for key in ('age_infant', 'age_toddler', 'age_preschool', 'age_school_age',
                        'prog_full_day', 'prog_part_day', 'prog_school_age'):
                if row.get(key) and flag(row[key]) is None:
                    raise ValueError('Unrecognized NS indicator: ' + key)
        normalized=[ns(r) for r in rows]
        detail={**source,'record_count':len(rows),'source_updated':datetime.fromtimestamp(meta['rowsUpdatedAt'],timezone.utc).isoformat(),'coverage_date':meta['metadata']['custom_fields']['Detailed Metadata'].get('Usage Considerations','Not supplied')}
    elif source['id'] == 'nb':
        normalized, detail = collect_nb(source)
    elif source['id'] in ('on', 'ab'):
        from west_central import collect_source
        normalized, detail = collect_source(source)
    elif source['id'] == 'mb':
        from manitoba import collect_source
        normalized, detail = collect_source(source)
    elif source['id'] == 'qc':
        from quebec import collect_source
        normalized, detail = collect_source(source)
    elif source['id'] == 'nl':
        from newfoundland import collect_source
        normalized, detail = collect_source(source)
    elif source['id'] in ('yt', 'nt', 'nu'):
        from territories import collect_source
        normalized, detail = collect_source(source)
    elif source['id'] == 'sk':
        from saskatchewan import collect_source
        normalized, detail = collect_source(source)
    elif source['id'] == 'pe':
        from pei import collect_source
        normalized, detail = collect_source(source)
    else:raise ValueError('No reviewed adapter for '+source['id'])
    return normalized, detail


def checked_time(value):
    stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if stamp.tzinfo is None or stamp > datetime.now(timezone.utc):
        raise ValueError('Invalid source check date')
    return stamp


def validate_records(rows, source):
    if len({r['id'] for r in rows}) != len(rows):
        raise ValueError('Duplicate facility identifiers')
    if (len(rows) < source['minimum_records']
            or any(not r.get('id') or not r.get('name') or r.get('source') != source['id'] for r in rows)):
        raise ValueError('Invalid or duplicate source records')


def retained_source(source, previous, error, attempted):
    old = next((s for s in (previous or {}).get('sources', []) if s['id'] == source['id']), None)
    if old is None:
        raise error
    if any(old.get(k) != source.get(k) for k in ('endpoint', 'licence_url')):
        # Only the reviewed GNWT cutover can retain a different source identity.
        from territories import NT_LEGACY, NT_DIRECTORY, NT_TERMS
        if (source['id'] != 'nt' or old.get('endpoint') != NT_LEGACY
                or old.get('licence_url') != 'https://www.gov.nt.ca/terms'
                or source['endpoint'] != NT_DIRECTORY or source['licence_url'] != NT_TERMS):
            raise error
    rows = [r for r in previous['facilities'] if r.get('source') == source['id']]
    validate_records(rows, source)
    if len(rows) != old['record_count']:
        raise ValueError('Retained source count mismatch')
    checked = old.get('checked_at', previous.get('checked_at'))
    checked_time(checked)
    detail = {**old, 'checked_at': checked, 'check_status': 'retained',
              'last_attempt_at': attempted, 'check_error': str(error)}
    detail.pop('check_failed_at', None)
    detail.pop('finder_comparison', None)
    detail.pop('finder_groups', None)
    detail.pop('directory_comparison', None)
    if source['id'] == 'nt':
        from check_nt_directory import matching_review, NT_DIRECTORY
        review = matching_review(detail, rows)
        if review:
            checked_time(review['reviewed_at'])
            detail['directory_comparison'] = review
            detail['url'] = NT_DIRECTORY
    detail.pop('directory_check_result', None)
    detail.pop('indexed_review_at', None)
    if source['id'] in ('yt', 'nu', 'nt'):
        from check_territory import matching_check
        receipt = matching_check(detail, rows)
        if receipt and receipt.get('method') == 'direct':
            stamp = receipt['checked_at']
            if checked_time(stamp) >= checked_time(checked):
                detail.update(checked_at=stamp, independent_checked_at=stamp)
                detail.pop('directory_checked_at', None)
        review = (receipt if receipt and receipt.get('method') == 'indexed_review' else (receipt or {}).get('indexed_review'))
        if review:
            stamp = review['reviewed_at']
            if checked_time(stamp) > checked_time(detail['checked_at']):
                detail['indexed_review_at'] = stamp
    print(f"::warning::{source['id'].upper()} source unavailable; retaining complete capture checked {detail['checked_at']}: {error}", flush=True)
    return rows, detail


def capture(records, sources, attempted):
    if len({r['id'] for r in records}) != len(records):
        raise ValueError('Duplicate facility identifiers')
    # The watchdog must never interpret a partial retry as a full fresh check.
    oldest = min((s['checked_at'] for s in sources), key=checked_time)
    return {'schema': 1, 'checked_at': oldest, 'last_attempt_at': attempted,
            'record_count': len(records), 'sources': sources,
            'retained_sources': [s['id'] for s in sources if s.get('check_status') == 'retained'],
            'facilities': sorted(records, key=lambda r: (r['province'], r['name'].lower(), r['id']))}


def collect(config, previous=None, only=None):
    from territories import NT_DIRECTORY, NT_LEGACY, NWTDirectoryMoved, PermissionPageUnavailable, SourceUnavailable
    from manitoba import ShortInventory, check_overlap
    from saskatchewan import RegistryShell
    sources, records = [], []
    attempted = datetime.now(timezone.utc).isoformat()
    ids = {s['id'] for s in config['sources']}
    if only and only not in ids: raise ValueError('Unknown source: ' + only)
    for source in sorted(config['sources'], key=lambda s: {'yt': 0, 'nu': 1, 'nt': 2}.get(s['id'], 3)):
        if only and source['id'] != only:
            old = next((s for s in (previous or {}).get('sources', []) if s['id'] == source['id']), None)
            if old is None: raise ValueError('A single-source recovery requires a complete prior capture')
            normalized = [r for r in previous['facilities'] if r.get('source') == source['id']]
            detail = {**old, 'checked_at': old.get('checked_at') or previous.get('checked_at')}
        else:
            print('Checking', source['id'].upper(), 'child-care source', flush=True)
            try:
                normalized, detail = collect_one(source)
                if source['id'] == 'mb':
                    check_overlap(normalized, detail, previous)
                if source['id'] == 'sk' and detail.get('collection_method') == 'service_registry':
                    from saskatchewan import earlier_contacts
                    earlier_contacts(normalized, detail, previous)
                if source.get('refresh_method') == 'browser_review':
                    # Loading a reviewed local file is not another check of the website.
                    checked_time(detail['checked_at'])
                    if detail.get('check_status') != 'reviewed': raise ValueError('Missing browser review status')
                else:
                    detail.update(checked_at=datetime.now(timezone.utc).isoformat(), check_status='verified', last_attempt_at=attempted)
            except NWTDirectoryMoved as error:
                if source['id'] != 'nt' or source['endpoint'] != NT_LEGACY:
                    raise
                normalized, detail = retained_source(source, previous, error, attempted)
                detail.update(check_failed_at='directory_moved', url=NT_DIRECTORY)
            except RegistryShell as error:
                if source['id'] != 'sk':
                    raise
                normalized, detail = retained_source(source, previous, error, attempted)
                detail['check_failed_at'] = 'interactive_registry'
            except ShortInventory as error:
                if source['id'] != 'mb':
                    raise
                normalized, detail = retained_source(source, previous, error, attempted)
                detail['check_failed_at'] = 'short_inventory'
                detail['finder_comparison'] = error.comparison(normalized)
                groups = error.groups(normalized)
                if groups:
                    detail['finder_groups'] = groups
            except (SourceUnavailable, urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as error:
                # Schema, licence, changed-PDF and malformed page errors must still fail.
                normalized, detail = retained_source(source, previous, error, attempted)
                if isinstance(error, PermissionPageUnavailable):
                    detail['check_failed_at'] = 'permission_page'
                    if source['id'] == 'yt':
                        from check_yukon_directory import RECEIPT, applies, confirm
                        receipt = json.loads(RECEIPT.read_text()) if RECEIPT.exists() else {}
                        if applies(receipt, source, normalized):
                            stamp = receipt['checked_at']
                            if checked_time(stamp) > checked_time(detail.get('directory_checked_at') or detail['checked_at']):
                                detail['directory_checked_at'] = stamp
                        try:
                            comparison = confirm(source, normalized)
                        except (SourceUnavailable, UnicodeError, ValueError) as reason:
                            detail['directory_check_result'] = 'unavailable'
                            print('::warning::Yukon directory-only comparison could not complete:', reason, flush=True)
                        else:
                            detail['directory_check_result'] = 'unchanged' if comparison else 'differs'
                            if comparison:
                                detail['directory_checked_at'] = comparison['checked_at']

        validate_records(normalized, source)
        lost = check_inventory(normalized, detail, previous)
        if lost and source['id'] == 'bc' and detail.get('collection_method') == 'arcgis':
            # The ArcGIS object-ID list can itself be short. Confirm a disappearance
            # against a complete WFS inventory, never against the page sequence.
            comparison = bc_openmaps()
            check_bc_rows(comparison)
            if {'bc-' + str(r['FACILITY_ID']) for r in comparison} != {r['id'] for r in normalized}:
                raise ValueError('BC facility IDs differ between ArcGIS and OpenMaps. Check both editions')
        records.extend(normalized); sources.append(detail)
    return capture(records, sources, attempted)


def seed_new_territories(previous, config):
    """Use reviewed dated captures only when introducing a previously absent source."""
    seed = json.loads((ROOT / 'data/initial-territorial-capture.json').read_text())
    prior = dict(previous or {})
    prior['sources'] = list(prior.get('sources', []))
    prior['facilities'] = list(prior.get('facilities', []))
    present = {s['id'] for s in prior['sources']}
    configured = {s['id']: s for s in config['sources']}
    for source in seed['sources']:
        if source['id'] in present or source['id'] not in configured: continue
        rows = [r for r in seed['facilities'] if r['source'] == source['id']]
        validate_records(rows, configured[source['id']])
        checked_time(source['checked_at'])
        if len(rows) != source['record_count']: raise ValueError('Initial territorial count mismatch')
        prior['sources'].append(source); prior['facilities'].extend(rows)
    return prior


def write_capture(data, *, root=None):
    target = (root or ROOT) / 'web/data/latest.json'; target.parent.mkdir(exist_ok=True)
    temporary = target.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n')
    temporary.replace(target)
    status = {k: data[k] for k in ('schema', 'checked_at', 'last_attempt_at', 'record_count', 'retained_sources')}
    automated = [s for s in data['sources'] if s.get('refresh_method') != 'browser_review']
    status['automated_checked_at'] = min((s['checked_at'] for s in automated), key=checked_time, default=None)
    status['reviewed_sources'] = {s['id']: s['checked_at'] for s in data['sources'] if s.get('refresh_method') == 'browser_review'}
    status['sources'] = [{k: s[k] for k in ('id', 'record_count', 'checked_at', 'check_status', 'last_attempt_at', 'check_failed_at',
                              'check_error', 'finder_comparison', 'finder_groups', 'directory_comparison', 'directory_checked_at', 'directory_check_result',
                              'independent_checked_at', 'indexed_review_at', 'collection_method') if k in s} for s in data['sources']]
    target.with_name('status.json').write_text(json.dumps(status, indent=2) + '\n')


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', help='Recheck one configured source; preserve all other check dates')
    args = parser.parse_args()
    target = ROOT / 'web/data/latest.json'
    previous = json.loads(target.read_text()) if target.exists() else None
    config = json.loads((ROOT / 'web/config.json').read_text())
    previous = seed_new_territories(previous, config)
    data = collect(config, previous, args.source)
    import alberta_inspections
    alberta_inspections.validate(data, previous)
    write_capture(data)
    if not args.source:
        import boarding_stops
        boarding_stops.refresh()
    print('Published', data['record_count'], 'facilities from', len(data['sources']), 'complete captures;',
          len(data['retained_sources']), 'source checks failed and retained their previous dates')
