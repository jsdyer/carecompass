import {readSnapshot} from './compact.mjs';
import {renderComparison} from './compare.mjs';
import {setupFinder} from './finder.mjs';
import {canFindStops,busPanel} from './nearby.mjs';
import {snapshot,inspectionPanel,reviewRows,renderChanges,verifyHistoryDigest} from './changes.mjs';
import {showTownLink,locationIndex,placeOptions} from './community.mjs';
import {searchIndex,postalSearch,postalCoverage,providerLookup,ontarioCapacityLookup,ONTARIO_ROOM_NOTE,latestOpening,manitobaNotice,comparisonDetails,validateCapture,ageResults,openingGroup,callGroups,followUps,inquiry,replyOptions,localDay,validDay,vacancyDays,contactCounts,localityKey,compareProviders,presentText,presentAddress,phoneParts,hasEmail,offersLanguage,loadSaved,saveEntries,safeURL,csv,vacancyLabel} from './model.mjs';
const $=id=>document.getElementById(id),el=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
// The build supplies the charts. Switching them works while the larger finder loads.
const shiftCard = $('shift-card');
const shiftOptions = ['overnight', 'weekend', 'both'];
if (shiftCard) {
  const buttons = [...shiftCard.querySelectorAll('[data-shift]')];
  function chooseShift(value) {
    for (const button of buttons) button.setAttribute('aria-pressed',String(value===button.dataset.shift));
    for (const view of shiftCard.querySelectorAll('[data-view]')) view.hidden = value!==view.dataset.view;
  }
  const requested = new URLSearchParams(location.search).get('shift');
  if (buttons.some(button=>button.dataset.shift===requested)) chooseShift(requested);
  for (const button of buttons) button.addEventListener('click',()=>{
    chooseShift(button.dataset.shift);
    const url = new URL(location.href);
    url.searchParams.set('shift',button.dataset.shift);
    history.replaceState(null,'',url);
  });
}
try {
const [config, words, initialCapture] = await Promise.all([
  readSnapshot('./config.json'), readSnapshot('./display-words.json'), readSnapshot('./data/latest.json')
]);
validateCapture(initialCapture);
if (globalThis.crypto?.subtle) await verifyHistoryDigest(initialCapture);
let data = initialCapture;
let browseProvince = '', directoryRows, cities;
const storage=(()=>{try{return localStorage;}catch{return null;}})();
let saved=loadSaved(storage),limit=config.page_size,filtered=[],map,layer;
const params = new URLSearchParams(location.search);
function selectValue(id, value) {
  const select = $(id);
  if (value && Array.from(select.options).some(option => option.value === value)) select.value = value;
}
const publishedNames = new Map(Array.from($('province').options, o => [o.value, o.textContent]));
let byCommunity;
const guideOptions = new Map(Array.from($('community').options).filter(o=>o.value).map(o=>[o.value,o]));
let locations, index;
const ageCoverage = new Map();
const finder = setupFinder({showSheet, jumpToResults});
function ensureTown(place) {
  if (!place || Array.from($('community').options).some(o=>o.value===place.key)) return;
  const group = el('optgroup');
  group.label = publishedNames.get(place.province) || place.province;
  const option = new Option(place.city, place.key);
  option.dataset.province = place.province;
  group.append(option);
  $('community').append(group);
}
function showPlaceOptions(query, province, enabled, placeQuery) {
  const box = $('place-options'), exact = $('exact-options');
  exact.replaceChildren();
  exact.hidden = true;
  const matches = !enabled ? [] : placeQuery ? [placeQuery] : placeOptions(locations.places, query, province);
  box.replaceChildren();
  box.hidden = !matches.length;
  if (box.hidden) return;
  box.append(el('strong','Search by community'));
  for (const place of matches) {
    const city = guideOptions.get(place.key)?.textContent || presentText(place.city, words);
    const button = el('button', city+', '+place.province);
    button.type = 'button';
    button.addEventListener('click', () => {
      ensureTown(place);
      $('query').value = '';
      $('community').value = place.key;
      $('community').dispatchEvent(new Event('change'));
      $('see-results').click();
    });
    box.append(button);
    // Enter jumps to the broad results. Offer an exact locality there too.
    if (place.slug === localityKey(query) && !serviceParams.some(id=>$(id).value)) {
      const count = filtered.filter(r=>r.province===place.province && localityKey(r.city)===place.slug).length;
      if (count && count < filtered.length) {
        if (exact.hidden) exact.append(el('span','These results also match names and addresses.'));
        const narrow = el('button','Only '+button.textContent+' · '+count.toLocaleString('en-CA'),'quiet');
        narrow.type = 'button';
        narrow.addEventListener('click',()=>button.click());
        exact.append(narrow);
        exact.hidden = false;
      }
    }
  }
}
function showLocalGuides(key) {
  const guide = guideOptions.get(key);
  const box = $('guide-link'), fees = $('fee-link');
  box.replaceChildren();
  fees.replaceChildren();
  box.hidden = !guide;
  fees.hidden = !guide?.dataset.fees;
  if (!guide) return;
  const a = el('a','Child care guide');
  a.setAttribute('aria-label',guide.textContent+' child care guide');
  a.href = './records/'+key+'/';
  a.referrerPolicy = 'no-referrer';
  box.append(a);
  if (guide.dataset.fees) {
    const fee = el('a','Compare fees');
    fee.setAttribute('aria-label','Compare fees in '+new URL(guide.dataset.fees, location.href).searchParams.get('region'));
    fee.href = './'+guide.dataset.fees;
    fee.referrerPolicy = 'no-referrer';
    fees.append(fee);
  }
}
const serviceParams = ['contact', 'age', 'program', 'hours', 'licence', 'language', 'vacancy'];
function updateCaptureCoverage() {
  const selected = $('province').value;
  const codes = new Set(data.facilities.map(row => row.province));
  const sources = data.sources.filter(source => codes.has(source.id.toUpperCase()));
  const names = sources.map(source => {
    const code = source.id.toUpperCase();
    return [code, source.province_name || publishedNames.get(code) || code];
  });
  $('province').replaceChildren(new Option('All regions', ''), ...names.map(([code, name]) => new Option(name, code)));
  selectValue('province', selected);
  $('coverage-count').textContent = data.facilities.length.toLocaleString('en-CA')+' listings in '+names.length+' '+(names.length === 1 ? 'region' : 'regions');
  $('coverage-names').textContent = new Intl.ListFormat('en-CA').format(names.map(([, name]) => name));
  locations = locationIndex(data.facilities, [...publishedNames, ...names]);
  ageCoverage.clear();
  for (const row of locations.directory) {
    const scope = ageCoverage.get(row.province) || {listed:0, total:0};
    scope.total++;
    if (Object.values(row.ages).includes(true)) scope.listed++;
    ageCoverage.set(row.province, scope);
  }
  directoryRows = locations.directory.sort(compareProviders);
  index = searchIndex(directoryRows);
  // Bucket the already sorted entries once per capture, with exactly the
  // same locality key as the general search. Reuse these for shortcut counts.
  byCommunity = new Map();
  for (const row of directoryRows) {
    const {key} = index.get(row);
    if (!byCommunity.has(key)) byCommunity.set(key,[]);
    byCommunity.get(key).push(row);
  }
  finder.setPlaces(names, ageCoverage, locations.places, config.example_communities || [], data===initialCapture, byCommunity);
  cities = new Map(Object.values(config.community_guides).flatMap(regions =>
    Object.values(regions).flat().map(name => [name.toUpperCase(), name])));
}
function updateCommunities() {
  const province = $('province').value;
  for (const group of $('community').querySelectorAll('optgroup')) {
    for (const option of group.children) {
      option.hidden = option.disabled = !byCommunity.has(option.value);
    }
    group.hidden = group.disabled = (!!province && group.firstElementChild?.dataset.province !== province)
      || Array.from(group.children).every(option => option.disabled);
  }
  const selected = $('community').selectedOptions[0];
  if (selected?.disabled || selected?.parentElement.disabled) $('community').value = '';
}
function hasShiftChart() {
  return data === initialCapture && shiftCard && shiftCard.dataset.capture === data.base_capture_sha256;
}
function updateServiceCoverage() {
  const selectedFilters = serviceParams.filter(id=>$(id).value).map(id=>[id,$(id).selectedOptions[0].textContent.split(' · ')[0]]);
  const province = $('province').value;
  const rows = province ? data.facilities.filter(r => r.province === province) : data.facilities;
  for (const [id, field] of [['age', 'ages'], ['program', 'programs'], ['hours', 'operating'], ['vacancy', 'vacancy']]) {
    const select = $(id);
    for (const option of select.options) {
      if (!option.value) continue;
      const supplied = id === 'vacancy'
        ? rows.some(r => option.value === 'unknown' ? r.vacancy == null : r.vacancy === (option.value === 'reported'))
        // A zero in the published Ontario chart must open an empty result,
        // never a broader list with the requested option silently removed.
        : (id === 'hours' && province === 'ON' && shiftOptions.includes(option.value) &&
           hasShiftChart())
          || rows.some(r => id === 'hours' && option.value === 'both'
            ? r.operating.overnight != null && r.operating.weekend != null
            : r[field][option.value] != null);
      option.hidden = option.disabled = !supplied;
    }
    if (select.selectedOptions[0]?.disabled) select.value = '';
    select.disabled = Array.from(select.options).every(option => !option.value || option.disabled);
    select.options[0].textContent = select.disabled ? 'Not supplied in this directory' :
      {age:'Any age', program:'Any program', hours:'Any / unknown', vacancy:'Any / unknown'}[id];
  }
  const licence = $('licence');
  $('licence-field').hidden = licence.disabled = province !== 'ON';
  if (licence.disabled) licence.value = '';
  const contact = $('contact');
  for (const [value, label, count] of [
    ['phone', 'Phone listed', rows.filter(r => r.phone?.trim()).length],
    ['email', 'Email listed', rows.filter(hasEmail).length]
  ]) {
    const option = contact.querySelector('[value="'+value+'"]');
    option.textContent = label+' · '+count.toLocaleString('en-CA')+(province ? ' in '+province : ' across Canada');
    option.disabled = !count;
  }
  if (contact.selectedOptions[0]?.disabled) contact.value = '';
  const language = $('language');
  for (const option of language.options) {
    if (option.value) option.hidden = option.disabled = !rows.some(r => offersLanguage(r, option.value));
  }
  $('language-field').hidden = language.disabled = Array.from(language.options).every(o => !o.value || o.disabled);
  if (language.selectedOptions[0]?.disabled) language.value = '';
  const note = $('age-coverage');
  const grouped = rows.some(r => r.ages.under36 != null);
  const separate = rows.some(r => r.ages.infant != null || r.ages.toddler != null);
  note.hidden = (!grouped || separate) && !['NB','MB'].includes(province);
  note.textContent = province === 'NB' ? 'Age groups reflect licensed capacity. Under 3 matches known infant places. Ask providers about toddler care.'
    : province === 'MB' ? 'Manitoba uses infant ages 0–2, nursery/preschool 2–6 and school age 6–12. Under 3 includes explicit infant listings.'
    : province === 'NL' ? 'Under 3 matches centres whose published minimum age is below 36 months. Read each centre’s exact age range; it may not accept every age under 3.'
    : 'This directory groups younger children under “Under 3 years”.';
  const removed = selectedFilters.filter(([id])=>!$(id).value).map(([,label])=>label);
  $('filter-change').textContent = removed.length
    ? 'This directory cannot filter by '+new Intl.ListFormat('en-CA').format(removed)+'. We cleared that selection. Ask providers directly.' : '';
  $('filter-change').hidden = !removed.length;
}
updateCaptureCoverage();
// Only published IDs can open a single record. Existing place, age and
// service links keep their usual behaviour even with an extra parameter.
let recordMode = params.has('provider') &&
  !['province','community','ageView','shift',...serviceParams].some(key=>params.has(key));
const record = recordMode && params.getAll('provider').length===1
  ? directoryRows.find(row=>row.id===params.get('provider')) : undefined;
if (!recordMode) selectValue('province', config.default_province);
selectValue('province', params.get('province'));
if (params.get('province') === $('province').value) browseProvince = $('province').value;
// A shared town can be smaller than the communities with dedicated guides.
const requestedTown = params.get('community');
if (requestedTown && params.getAll('community').length === 1 && params.getAll('province').length === 1 &&
    $('province').value && params.get('province') === $('province').value) {
  const code = $('province').value;
  // Older links may include a repeated province from the original city field.
  // A full place name such as Fort Saskatchewan, AB takes precedence
  // over treating the last word as a province on an older shared link.
  // Compare the published name first. localityKey strips comma-separated
  // province codes, including conflicting ones that must show a warning.
  const requestedName = requestedTown.trim().normalize('NFC').toUpperCase();
  const exact = locations.places.some(place => place.province === code &&
    place.city.trim().normalize('NFC').toUpperCase() === requestedName);
  const region = exact ? null : locations.split(requestedTown);
  const town = region ? (region.province === code ? region.city : '') : requestedTown;
  const key = code.toLowerCase() + '-' + localityKey(town);
  if (byCommunity.has(key) && !Array.from($('community').options).some(o => o.value === key)) {
    // A school directory may use title case where a provincial feed uses capitals.
    // Match the full locality in this province. Display only the published label.
    const name = town.trim().normalize('NFC').toUpperCase();
    const match = directoryRows.find(r => r.province === code && !/[0-9@#]/.test(r.city) &&
      r.city.trim().normalize('NFC').toUpperCase() === name && localityKey(r.city) === localityKey(town));
    if (match) ensureTown({city:match.city,province:code,key});
  }
  selectValue('community', key);
}
for (const name of serviceParams) selectValue(name, params.get(name));
updateServiceCoverage();
updateCommunities();
if (requestedTown && !$('community').value) {
  const warning = el('p','We couldn’t match the community in this link. Results cover a wider area. Choose a community to narrow them.','notice');
  warning.setAttribute('role','status');
  $('filter-change').before(warning);
  const dismissOn = {province:'change', community:'change', query:'input', reset:'click', 'restore-directory':'click'};
  for (const [id,event] of Object.entries(dismissOn)) {
    $(id).addEventListener(event, () => warning.remove(), {once:true});
  }
}
let ageView = $('age').value && ['ask','openings'].includes(params.get('ageView')) ? params.get('ageView') : 'listed';
if ($('province').value || $('age').value || $('community').value) $('place-panel').open = true;
if (serviceParams.some(name => name !== 'age' && $(name).value)) $('filter-panel').open = true;
function updatePublicLink() {
  if (!$('age').value) ageView = 'listed';
  if (data !== initialCapture) return;
  const current = new URL(location.href);
  if (current.hash === '#status' || current.hash === '#shift-card') current.hash = '';
  for (const name of ['community', 'province', 'ageView', 'provider', ...serviceParams]) current.searchParams.delete(name);
  const selected = $('community').selectedOptions[0];
  if ($('province').value && (browseProvince || selected?.value || serviceParams.some(name => $(name).value))) current.searchParams.set('province', $('province').value);
  if (selected?.value) current.searchParams.set('community', selected.textContent);
  for (const name of serviceParams) if ($(name).value) current.searchParams.set(name, $(name).value);
  if (ageView !== 'listed') current.searchParams.set('ageView', ageView);
  history.replaceState(null, '', current);
}

function persist(){
  const ok=saveEntries(storage,saved);
  const message=ok?'Shortlist saved on this device.':'Browser storage is unavailable. Keep this tab open and export your shortlist.';
  if ($('call-storage').textContent !== message) $('call-storage').textContent=message;
  if ($('storage-status').textContent !== message) $('storage-status').textContent=message;
}
function link(text,url){const a=el('a',text);a.href=safeURL(url)||'#';a.target='_blank';a.rel='noopener noreferrer';return a;}
function phoneLine(row) {
  const phones = el('span');
  const parts = phoneParts(row.phone);
  if (!parts.length) return el('span', row.province === 'ON'
    ? 'No matched phone. Search Ontario by provider name and check the street.'
    : hasEmail(row) ? 'Phone not supplied. You can email this provider.' : 'Phone not supplied in this directory.', 'small');
  for (const part of parts) {
    if (part.href) {
      const tel = el('a',part.label);
      tel.href = part.href;
      phones.append(tel);
    } else phones.append(document.createTextNode(part.label));
  }
  return phones;
}
function contactLinks(row,shared=false) {
  const contacts = el('div',undefined,'actions');
  if (!shared) contacts.append(phoneLine(row));
  if (hasEmail(row)) {
    const email = el('a', row.province === 'MB' ? row.email : 'Email provider');
    email.href = 'mailto:'+row.email;
    contacts.append(email);
  }
  const lookup = providerLookup(row);
  if (lookup) {
    const label = lookup !== row.official_url && row.province === 'NT' ? 'Search the NWT directory ↗'
      : ontarioCapacityLookup(row) ? 'Check phone and capacity in Ontario’s finder ↗'
      : row.province === 'ON' ? 'Search Ontario’s finder ↗' : 'Official provider listing';
    contacts.append(link(label,lookup));
  }
  if (safeURL(row.website)) contacts.append(link('Provider website ↗',row.website));
  if (row.province === 'ON' && row.phone) {
    const source = data.sources.find(s => s.id === 'on');
    if (source?.phone_checked_at) contacts.append(el('span','Ontario finder · checked '+source.phone_checked_at.slice(0,10),'small'));
  }
  return contacts;
}
function excludedPoint(row) {
  return (config.excluded_map_points?.[row.province] || []).some(([lon,lat]) =>
    row.coordinates?.[0] === lon && row.coordinates?.[1] === lat);
}
function hasPoint(row) {
  const point = row.coordinates;
  return !row.location_withheld && !excludedPoint(row) && Array.isArray(point) && point.length === 2 &&
    point.every(Number.isFinite) && Math.abs(point[0]) <= 180 && Math.abs(point[1]) <= 90;
}
function reportAge(days) {
  return days === 0 ? 'Report dated today' : days === 1 ? 'Report dated yesterday' : days+' days since the vacancy report';
}
function card(row) {
  const node=el('article',undefined,'card');
  const name = presentText(row.name, words);
  const title = el('h2',name);
  if (data===initialCapture && !recordMode) {
    const a = el('a',name);
    a.href = '?'+new URLSearchParams({provider:row.id})+'#status';
    a.referrerPolicy = 'no-referrer';
    title.replaceChildren(a);
  }
  const address = el('p',presentAddress(row.address,cities,words),'address');
  const verified = recordMode && (data.sources.find(source=>source.id===row.source)?.checked_at || data.checked_at);
  node.append(el('span',[row.province,row.type,verified && 'Checked '+verified.slice(0,10)].filter(Boolean).join(' · '),'eyebrow'),title,address);
  if (ageView === 'ask') node.append(el('p',askLabel(),'age-question'));
  const badges=el('div',undefined,'badges');
  const youngAges = row.ages.infant != null || row.ages.toddler != null
    ? [['infant','Infant'],['toddler','Toddler']] : [['under36','Under 3']];
  for(const [k,label] of [...youngAges,['preschool','Preschool'],['school','School age']])if(row.ages[k]===true)badges.append(el('span',label));if(!badges.children.length)badges.append(el('span',row.age_range?'See age range below':Object.values(row.ages).some(value=>value != null)?'No age group confirmed':'Ages not supplied'));node.append(badges);
  if(row.age_range || (row.hours && row.hours !== 'Not supplied')) node.append(el('p',row.age_range || row.hours));
  if (row.contact_note) node.append(el('p',row.contact_note,'small'));
  if (row.address_kind) node.append(el('p',row.address_kind+'. Confirm the care location with the provider.','small'));
  if (row.source_edition) node.append(el('p',row.source_region+' directory edition: '+row.source_edition,'small'));
  const opening = vacancyLabel(row);
  if (opening) {
    const days = vacancyDays(row,localDay());
    const note = el('p',opening+(days===null?'':' · '+reportAge(days)),'vacancy');
    if (row.vacancy && $('age').value) {
      const group = openingGroup(row, $('age').value);
      note.prepend(el('span',group ? 'Opening reported · '+group : 'Check which ages the opening covers','opening-group'));
    }
    node.append(note);
  }
  if (row.province === 'ON') {
    const options = ['overnight','weekend'].filter(key=>row.operating[key] === true);
    if (options.length) {
      const edition = data.sources.find(s=>s.id==='on')?.coverage_date;
      node.append(el('p','Licence '+row.id.slice(3)+(edition ? ' · '+edition : '')+' lists '+
        options.join(' and ')+' care. Confirm hours and openings.','licence-note'));
    }
  }
  if (row.province === 'ON' && /agency/i.test(row.type)) {
    node.append(el('p','Agency office. Contact it for participating child-care homes.','small'));
  }
  if (row.province === 'AB' && /\bclosed\b/i.test(row.name)) {
    node.append(el('p','The provincial listing says “closed”. Check its current status with Alberta.','inspection-note'));
  }
  if (row.province === 'AB' && /home.based/i.test(row.type)) {
    node.append(el('p','This address may be an agency office. Contact the program for participating homes.','small'));
  }
  if (row.province === 'QC' && row.source_rows > 1) {
    node.append(el('p','Several provincial records share this name and address. Confirm licensed capacity with the provider.','small'));
  }
  if (row.ab_history) node.append(inspectionPanel(row,data.sources.find(s=>s.id==='ab'),link,undefined,data===initialCapture));
  const details = el('details');
  const checkCapacity = ontarioCapacityLookup(row);
  details.append(el('summary',checkCapacity ? 'Directory details and licensed capacity' : 'Directory details'));
  if (checkCapacity) {
    details.append(el('p','Ontario’s spreadsheet omits phone numbers and capacity. Search the provincial finder by centre name and match the street address.'));
    details.append(el('p',ONTARIO_ROOM_NOTE));
  }
  if (row.province === 'NT' && row.ccfr) {
    details.append(el('p','Child Care Fee Reduction (CCFR) subsidy: '+row.ccfr+' in the territorial listing. Confirm current participation and fees with the provider.'));
  }
  if (row.ccfr_note) details.append(el('p',row.ccfr_note));
  if (row.province === 'NL' && typeof row.operating_grant === 'boolean') {
    details.append(el('p','Operating Grant Program: '+(row.operating_grant?'Yes':'No')+' in the provincial listing. Confirm current participation and fees with the centre.'));
  }
  if (row.capacity != null) details.append(el('p','Licensed capacity: '+row.capacity+' (not available places)'));
  if (row.capacity_by_age) {
    const counts = [['infant','Infant'],['preschool','Preschool'],['school','School age']]
      .filter(([key]) => Number.isInteger(row.capacity_by_age[key]))
      .map(([key, label]) => label+' '+row.capacity_by_age[key]);
    if (counts.length) details.append(el('p','Licensed places by age: '+counts.join(' · ')));
  }
  const programs = [['full_day','Full day'],['part_day','Part day'],['preschool','Licensed preschool'],
    ['school','School age'],['daycare','Daycare'],['school_kindergarten','Kindergarten'],['school_grades','School grades']]
    .filter(([key]) => row.programs[key] === true).map(([,label]) => label);
  if (programs.length) details.append(el('p','Listed programs: '+programs.join(' · ')));
  for (const date of row.inspection_dates) details.append(el('p',date.type+' inspection: '+date.date));
  if (row.languages && row.languages !== 'None') details.append(el('p',(['NB','ON','MB'].includes(row.province) ? 'Language of service: ' : 'Additional languages: ')+row.languages));
  if (row.hours && row.hours !== 'Not supplied' && row.age_range) details.append(el('p','Hours: '+row.hours));
  if (row.source_name && safeURL(row.name_source_url)) {
    details.append(el('p','Provincial registry name: '+row.source_name),link('Provider name reference ↗',row.name_source_url));
  }
  const inspected=safeURL(row.inspection_url);
  if (inspected) details.append(link('Official inspection information ↗',inspected));
  if (details.children.length > 1) node.append(details);
  const contacts = contactLinks(row);
  if (hasPoint(row)) {
    const locate = el('button','Show on map','quiet');
    locate.setAttribute('aria-label','Show on map · '+presentText(row.name,words));
    locate.addEventListener('click',()=> {
      if ($('map-panel').hidden) toggleMap(true,row);
      const marker = markers.get(row.coordinates.join(','));
      map.setView(marker.getLatLng(),16,{animate:false});
      map.closePopup();
      selectedProvider = row;
      marker.openPopup();
      $('map').focus({preventScroll:true});
      $('map-panel').scrollIntoView({block:'start'});
    });
    contacts.append(locate);
  } else if (row.location_withheld) {
    node.append(el('p','Location withheld. Only the published postal prefix is shown.','small'));
  } else contacts.append(el('span',excludedPoint(row)
    ? 'Map omitted. The directory uses this point for different communities. Confirm the street address with the provider.'
    : 'No map point in this directory.','small'));
  address.after(contacts);
  if (data===initialCapture && hasPoint(row) && canFindStops(row)) node.append(busPanel(row));
  const button = el('button', saved[row.id] ? 'Remove from shortlist' : 'Add to shortlist', saved[row.id] ? 'quiet' : '');
  button.setAttribute('aria-pressed',String(!!saved[row.id]));
  button.dataset.shortlist = row.id;
  button.addEventListener('click', () => {
    if (saved[row.id]) {
      const {note,status,reply,followUp} = saved[row.id];
      if ((note || reply || followUp || status !== 'To contact') &&
          !confirm('Remove '+presentText(row.name,words)+' and delete its notes and call history from this device?')) return;
      delete saved[row.id];
    }
    else saved[row.id] = {status:'To contact', note:'', updated:new Date().toISOString(),
      ...(data===initialCapture ? snapshot(row,data.sources.find(s=>s.id===row.source)) : {})};
    persist();
    render();
    // Rendering replaces every card. Keep keyboard users at their provider.
    const replacement = $('results').querySelector('[data-shortlist="' + CSS.escape(row.id) + '"]');
    (replacement || $('status')).focus();
  });
  node.append(button);
  if (data===initialCapture && saved[row.id]) {
    const review=el('button', $('comparison').hidden ? 'Call plan and updates' : 'Compare saved listings','quiet');
    review.addEventListener('click',()=>showSheet(row.id));
    node.append(document.createTextNode(' '),review);
  }
  if(saved[row.id]){const form=el('div',undefined,'plan');const label=el('label','Contact status'),select=el('select');for(const status of ['To contact','Contacted','Waitlisted','Visit booked','Place offered','Not a fit']){const o=el('option',status);o.value=status;select.append(o);}select.value=saved[row.id].status;label.append(select);const notes=el('label','Private contact notes'),textarea=el('textarea');textarea.value=saved[row.id].note;textarea.placeholder='Fees, next call, questions…';textarea.maxLength=3000;notes.append(textarea);for(const input of [select,textarea])input.addEventListener(input===textarea?'input':'change',()=>{Object.assign(saved[row.id],{status:select.value,note:textarea.value,updated:new Date().toISOString()});persist();if(input===select)renderSheet();});form.append(label,notes);node.append(form);}return node;
}
const quick = [['phone','contact','Phone listed'], ['email','contact','Email listed'], ['reported','vacancy','Past opening reports']];
for (const [value,id] of quick) {
  $('quick-'+value).addEventListener('click', () => {
    $(id).value = $(id).value === value ? '' : value;
    $(id).dispatchEvent(new Event('change'));
    if ($('quick-'+value).hidden || $('narrow').hidden) $('status').focus();
  });
}
function formatReport(day) {
  return new Date(day+'T00:00:00Z').toLocaleDateString('en-CA',{year:'numeric',month:'short',day:'numeric',timeZone:'UTC'});
}
function renderCounts() {
  const counts = contactCounts(filtered);
  $('narrow').hidden = !filtered.length && !$('contact').value && !$('vacancy').value;
  for (const [value,id,label] of quick) {
    const button = $('quick-'+value);
    const active = $(id).value === value;
    const anyAge = value === 'reported' && !!$('age').value;
    // Avoid a no-op filter where every match already has that contact method.
    const alreadyAll = value !== 'reported' && counts[value] === filtered.length && !!$('community').value;
    button.hidden = !active && (!counts[value] || !!$(id).value || anyAge || alreadyAll);
    button.setAttribute('aria-pressed',String(active));
    button.textContent = (anyAge ? 'Reports for any age' : label)+' · '+counts[value].toLocaleString('en-CA')+(active?' ×':'');
    button.title = active ? 'Remove this filter' : 'Show only these listings';
  }
  const unknown = counts.unknown.toLocaleString('en-CA');
  const missing = filtered.length && counts.unknown === filtered.length ? 'No opening information for these matches.' :
    counts.unknown ? 'Opening status missing for '+unknown+'.' : '';
  const newest = !$('age').value && latestOpening(filtered);
  const advice = newest ? 'Newest opening report · '+formatReport(newest)+'. Call to check current space.'
    : 'Ask providers about space and waitlists.';
  $('opening-summary').textContent = $('age').value ? missing : filtered.length ? [missing, advice].filter(Boolean).join(' ') : '';
}
for (const option of $('age').options) {
  if (option.value) $('sheet-age').append(new Option(option.textContent,option.value));
}
function preferredAge() {
  const key = $('sheet-age').value === 'search' ? $('age').value : $('sheet-age').value;
  const label = [...$('sheet-age').options].find(o=>o.value===key)?.textContent;
  return {key, label:key ? label : ''};
}
function updateDraft() {
  $('draft-text').textContent = inquiry(preferredAge().label,$('start-month').value);
  $('copy-result').textContent = '';
}
$('start-month').addEventListener('input',updateDraft);
$('draft-toggle').addEventListener('click',()=>{
  $('draft').hidden = !$('draft').hidden;
  $('draft-toggle').setAttribute('aria-expanded',String(!$('draft').hidden));
  updateDraft();
});
$('copy-inquiry').addEventListener('click',async()=>{
  try {
    await navigator.clipboard.writeText($('draft-text').textContent);
    $('copy-result').textContent = 'Inquiry copied. Paste it into your message.';
  } catch {
    $('draft-text').focus();
    $('copy-result').textContent = 'Select the text above and copy it manually.';
  }
});

function renderFollowUps(rows) {
  const callbacks = followUps(rows,saved);
  $('callbacks').hidden = !callbacks.length;
  const today = localDay();
  $('callback-list').replaceChildren(...callbacks.map(row=>{
    const date = saved[row.id].followUp;
    const prefix = date < today ? 'Overdue · ' : date === today ? 'Today · ' : '';
    const jump = el('button',prefix+date+' · '+presentText(row.name,words),'quiet');
    jump.type = 'button';
    jump.addEventListener('click',()=>{
      const target = $('sheet-'+row.id);
      target.focus({preventScroll:true});
      target.scrollIntoView({block:'start'});
    });
    return jump;
  }));
}
function responseFields(row,rows) {
  const record = saved[row.id];
  const fields = el('div',undefined,'sheet-reply private');
  const reply = el('select');
  reply.append(new Option('No outcome recorded',''),...replyOptions.map(name=>new Option(name,name)));
  reply.value = record.reply || '';
  const response = el('label','My call outcome');
  const stamp = el('span',undefined,'small');
  const updateStamp = () => { stamp.textContent = record.replyDate ? 'Recorded '+record.replyDate : ''; };
  updateStamp();
  response.append(reply,stamp);
  const follow = el('label','Follow up on');
  const input = el('input');
  input.type='date';
  input.autocomplete='off';
  input.value=record.followUp || '';
  follow.append(input);
  reply.addEventListener('change',()=>{
    record.reply = reply.value;
    record.replyDate = reply.value ? localDay() : '';
    record.updated = new Date().toISOString();
    updateStamp();
    persist();
  });
  input.addEventListener('input',()=>{
    if (input.validity.badInput) return;
    record.followUp = validDay(input.value);
    record.updated = new Date().toISOString();
    persist();
    renderFollowUps(rows);
  });
  fields.append(response,follow);
  return fields;
}
function sheetEntry({row,ageFit,days},age,shared,rows) {
  const entry = el('section');
  entry.id='sheet-'+row.id;
  entry.tabIndex=-1;
  const title = el('h3',presentText(row.name,words));
  title.id='sheet-name-'+row.id;
  entry.setAttribute('aria-labelledby',title.id);
  entry.append(el('strong',saved[row.id].status,'eyebrow'),title,
    el('p',presentAddress(row.address,cities,words)+' · '+row.province));
  if (age.key) entry.append(el('p',age.label+' · '+['Age group listed','Ask about this age','Age group not marked'][ageFit],'age-result'));
  const ages = [['infant','Infant'],['toddler','Toddler'],['under36','Under 3'],['preschool','Preschool'],['school','School age']]
    .filter(([key])=>row.ages[key]===true).map(([,label])=>label);
  const group = openingGroup(row, age.key);
  if (group) entry.append(el('p','Opening reported · '+group,'opening-group'));
  if (row.age_range || ages.length || !age.key) {
    entry.append(el('p',row.age_range || ages.join(' · ') || 'Ask about ages'));
  }
  entry.append(el('p',vacancyLabel(row)||'No opening information supplied.'));
  if (days !== null) entry.append(el('p',reportAge(days),'report-age'));
  const contacts = contactLinks(row,shared);
  if (hasEmail(row)) contacts.querySelector('a[href^="mailto:"]').textContent=row.email;
  if (contacts.childElementCount) entry.append(contacts);
  if (data===initialCapture && hasPoint(row) && canFindStops(row)) entry.append(busPanel(row));
  if (row.contact_note) entry.append(el('p',row.contact_note,'small'));
  if (safeURL(row.inspection_url)) entry.append(link('Official inspection information ↗',row.inspection_url));
  const source=data.sources.find(source=>source.id===row.province.toLowerCase());
  if (row.ab_history) entry.append(inspectionPanel(row,source,link,data===initialCapture ? saved[row.id].baseline : undefined,data===initialCapture));
  const checked=source?.checked_at || data.checked_at;
  if(typeof checked==='string') entry.append(el('p','Directory check · '+checked.slice(0,10),'small'));
  entry.append(responseFields(row,rows));
  if (rows.length>1) {
    const back = el('button','Back to comparison','quiet private back-to-compare');
    back.type='button';
    back.addEventListener('click',()=>{
      const toggle = $('compare-toggle');
      if (toggle.getAttribute('aria-expanded')==='false') toggle.click();
      toggle.focus({preventScroll:true});
      toggle.scrollIntoView({block:'start'});
    });
    entry.append(back);
  }
  entry.append(
    el('p','Start or waitlist ____________________','write-in'),el('p','Monthly cost ______________________','write-in'),
    el('p','Follow up _________________________','write-in'));
  return entry;
}
function showSheet(providerId) {
  $('call-sheet').open=true;
  renderSheet();
  const toggle = $('compare-toggle');
  if (toggle && toggle.getAttribute('aria-expanded')==='false') toggle.click();
  const columns = Array.from($('comparison').querySelectorAll('select'));
  if (providerId && columns.length===2 && !columns.some(column=>column.value===providerId)) {
    columns[1].value=providerId;
    columns[1].dispatchEvent(new Event('change'));
  }
  $('call-sheet').querySelector('summary').focus({preventScroll:true});
  $('call-sheet').scrollIntoView({block:'start'});
}
function renderSheet() {
  const total = Object.keys(saved).length;
  $('call-sheet').hidden = !total;
  $('sheet-list').replaceChildren();
  $('changes').hidden=true;
  $('changes').replaceChildren();
  $('callback-list').replaceChildren();
  const counter=$('change-count');
  counter.hidden=true;
  if (!total) {
    $('call-sheet').open=false;
    renderComparison($('comparison'),[],saved,words,cities);
    return;
  }
  const rows = directoryRows.filter(row => Object.hasOwn(saved,row.id));
  const entries=data===initialCapture ? reviewRows(rows,data.sources,saved) : [];
  const count=entries.filter(item=>item.attention).length;
  if (data===initialCapture && (count || total>rows.length)) {
    counter.textContent=[count && count+' to review',total>rows.length && (total-rows.length)+' missing'].filter(Boolean).join(' · ');
    counter.hidden=false;
  }
  if (!$('call-sheet').open) {
    if (rows.length < 2) renderComparison($('comparison'),rows,saved,words,cities);
    else $('comparison').hidden=false;
    return;
  }
  renderComparison($('comparison'),rows,saved,words,cities);
  const age = preferredAge();
  if (entries.length) renderChanges($('changes'),entries,name=>presentText(name,words),(row,source)=>{
    const current=snapshot(row,source);
    if (data!==initialCapture || !current.baseline || !saved[row.id]) return;
    Object.assign(saved[row.id],current);
    persist();
    render();
    $('call-sheet').querySelector('summary').focus();
  });
  const groups = callGroups(rows,age.key,localDay());
  const numbers = new Set(rows.flatMap(row=>phoneParts(row.phone)).map(part=>part.href).filter(Boolean)).size;
  const pending = rows.filter(row=>saved[row.id].status==='To contact').length;
  const missing = total-rows.length;
  $('order-hint').textContent = (age.key ? age.label+' matches first, then unknown ages and other groups. ' : '')+
    'Within each group, single phone numbers come first, then newer vacancy reports. An opening may be for another age.';
  $('sheet-status').textContent = rows.length+' listed · '+numbers+' distinct '+(numbers===1?'number':'numbers')+
    ' · '+pending+' marked “To contact”'+
    (missing?' · '+missing+' missing from this directory edition. A missing listing does not confirm a closure. Their saved notes remain on this device if storage is available.':'');
  $('print-sheet').disabled = !rows.length;
  updateDraft();
  renderFollowUps(rows);
  for (const group of groups) {
    const shared = group.length > 1;
    const block = shared ? el('div',undefined,'call-group shared') : $('sheet-list');
    if (shared) {
      const title = el('p');
      title.append(el('strong','One number · '+group.length+' listings · '),phoneLine(group[0].row));
      block.append(title);
      $('sheet-list').append(block);
    }
    for (const item of group) block.append(sheetEntry(item,age,shared,rows));
  }
}
$('sheet-age').addEventListener('change',renderSheet);
$('call-sheet').addEventListener('toggle',renderSheet);
$('print-sheet').addEventListener('click',()=>{
  document.body.classList.add('printing-sheet');
  window.print();
});
window.addEventListener('afterprint',()=>document.body.classList.remove('printing-sheet'));

const ageLabel = () => $('age').selectedOptions[0].textContent;
const askLabel = () => 'Ask about care · '+ageLabel();
for (const key of ['listed','ask','openings']) {
  $('age-'+key).addEventListener('click', () => {
    ageView = key === 'openings' && ageView === key ? 'listed' : key;
    limit = config.page_size;
    updatePublicLink();
    render();
    if ($('age-results').hidden) $('status').focus();
  });
}
function showAgeResults(groups) {
  const {listed, ask, openings} = groups;
  const asking = ageView === 'ask', reports = ageView === 'openings';
  const box = $('age-results');
  box.hidden = !$('age').value || (!ask.length && !openings.length && ageView === 'listed');
  if (box.hidden) return;
  $('age-title').textContent = ageLabel();
  for (const key of ['listed','ask']) {
    const btn = $('age-'+key);
    btn.setAttribute('aria-pressed',String(ageView === key));
    btn.querySelector('strong').textContent = groups[key].length.toLocaleString('en-CA');
  }
  $('age-ask').hidden = !asking && !ask.length;
  $('age-openings').hidden = asking || (!reports && !openings.length);
  $('age-openings').setAttribute('aria-pressed',String(reports));
  $('age-openings').textContent = 'Past opening reports for this age · '+openings.length.toLocaleString('en-CA')+(reports?' ×':'');
  let message;
  if (asking) {
    message = 'This age group is unclear. Add providers to your shortlist to ask about ages and space.';
  } else if (reports) {
    message = openings.length
      ? 'Newest opening report · '+formatReport(openings[0].vacancy_updated)+'. Call to check whether space is still available.'
      : 'No dated reports match these filters. Choose Age listed to see who to call.';
  } else if (!listed.length) {
    message = 'No listing confirms this age. Try Providers to ask before ruling out this area.';
  } else {
    message = ask.length ? ask.length.toLocaleString('en-CA')+(ask.length === 1 ? ' listing has' : ' listings have')+' no details for this age. See Providers to ask.'
      : 'Call to confirm current openings for this age.';
  }
  if (ageView === 'listed' && openings.length)
    message += ' Newest opening report for this age · '+formatReport(openings[0].vacancy_updated)+'.';
  $('age-explanation').textContent = message;
}

function showPostalSearch(filters) {
  const box = $('postal-options'), code = postalSearch(filters.q);
  box.replaceChildren();
  box.hidden = !code;
  if (!code) return;
  const prefix = code.slice(0,3);
  const {total,covered,missing} = postalCoverage(directoryRows,filters.province,code.length);
  const regions = missing.map(region=>publishedNames.get(region)||region);
  const name = code.length === 6 ? 'Full postal codes' : 'Postal areas';
  const message = [];
  if (regions.length && !filtered.length) message.push(name+' are missing from the directory for '+new Intl.ListFormat('en-CA').format(regions)+'. Search by community there.');
  if (covered > 0 && covered < total && filters.province)
    message.push('Only '+covered.toLocaleString('en-CA')+' of '+total.toLocaleString('en-CA')+' listings in this province or territory include '+name.toLowerCase()+'.');
  if (covered) message.push('Postal matches can include mailing addresses. Results are not ranked by distance.');
  box.append(el('p',message.join(' ')));
  if (code.length === 6) {
    const wider = ageResults(directoryRows,{...filters,q:prefix},index)[ageView];
    if (wider.length > filtered.length) {
      const button = el('button','Search postal area '+prefix+' · '+wider.length.toLocaleString('en-CA'),'quiet');
      button.type = 'button';
      button.addEventListener('click',()=>{
        $('query').value = prefix;
        $('query').dispatchEvent(new Event('input'));
        jumpToResults();
      });
      box.append(button);
    }
  }
  const clear = el('button','Search by community instead','quiet');
  clear.type = 'button';
  clear.addEventListener('click',()=>{
    $('query').value = '';
    $('query').dispatchEvent(new Event('input'));
    $('query').focus();
  });
  box.append(clear);
}

function render() {
  const province = $('province').value;
  const q = $('query').value.trim();
  const community = $('community').value;
  const usingShortlist = $('saved-only').checked;
  const hasServices = serviceParams.some(id => $(id).value);
  const active = recordMode || !!(q || community || (province && browseProvince === province) || hasServices || usingShortlist);
  // A city paired with a province is an exact directory search. Typing alone
  // never sets the shareable URL. Do not override a conflicting selected filter.
  const place = locations.qualifiedPlace(q);
  const conflict = place && ((province && place.province !== province) || (community && place.key !== community));
  const filters = {q:place ? '' : q, province, community:place?.key || community, contact:$('contact').value, age:$('age').value, program:$('program').value, hours:$('hours').value,
    language:$('language').value, licence:$('licence').value, vacancy:$('vacancy').value, ...(usingShortlist ? {saved:Object.keys(saved)} : {})};
  const candidates = recordMode ? (record ? [record] : [])
    : filters.community ? byCommunity.get(filters.community) || [] : directoryRows;
  const groups = ageResults(active && !conflict ? candidates : [], filters,index);
  filtered = groups[ageView];
  showPostalSearch(filters);
  const canShare = !usingShortlist && data===initialCapture;
  showPlaceOptions(q, province, canShare && !community && !conflict, place);
  const recordKey = recordMode && record ? index.get(record).key : '';
  showLocalGuides(canShare && !conflict && (place || !q) ? recordKey || filters.community : '');
  const town = $('all-in-town');
  town.replaceChildren();
  town.hidden = !recordKey || !guideOptions.has(recordKey);
  if (!town.hidden) {
    const city = guideOptions.get(recordKey).textContent;
    const a = el('a','All in '+city);
    a.href = '?'+new URLSearchParams({province:record.province,community:city})+'#status';
    a.referrerPolicy = 'no-referrer';
    town.append(a);
  }
  $('results').classList.toggle('single-record',recordMode);
  showTownLink($('school-link'),canShare ? filtered : [],q,filters.community);
  showAgeResults(groups);
  const name = $('province').selectedOptions[0]?.textContent;
  $('browse-province').hidden = !province || !!q || !!community || hasServices || usingShortlist || browseProvince === province;
  $('browse-province').textContent = 'Browse '+province;
  $('browse-province').setAttribute('aria-label','Browse all '+name+' listings');
  const savedCount = Object.keys(saved).length;
  $('saved-count').textContent = savedCount.toLocaleString('en-CA');
  $('export').hidden = !savedCount;
  $('see-results').hidden = !active;
  const count = filtered.length.toLocaleString('en-CA');
  $('see-results').dataset.view = !filtered.length && ageView==='listed' && groups.ask.length ? 'ask' : ageView;
  $('see-results').textContent = $('see-results').dataset.view === 'ask' && ageView === 'listed'
    ? groups.ask.length.toLocaleString('en-CA')+' age unconfirmed ↓'
    : count+(filtered.length === 1 ? ' result' : ' results')+' ↓';
  $('shift-return').hidden = true;
  if (shiftCard) shiftCard.hidden = !!(active || province || !hasShiftChart());
  finder.update({active,province,community,q,savedCount,usingShortlist,serviceParams,empty:!filtered.length,conflict});
  renderCounts();
  if (recordMode) $('narrow').hidden = true;
  renderSheet();
  const scope = $('scope-note');
  const messages = {
    MB:'Some Manitoba providers list only an email. Choose Phone listed in the filters if you need to call. Hidden locations remain searchable by the published postal prefix.',
    BC:'B.C. lists licensed facilities receiving provincial funding. Other licensed providers may be absent.',
    ON:'Ontario includes child-care centres and home child care agency offices. Contact an agency for participating homes.',
    AB:(data===initialCapture?'Open Inspection history on a listing. Save programs to compare findings and licensed places in your call sheet. ':'')+
      'Home-based program addresses can be agency offices. Ask the program for participating homes.',
    QC:'Québec covers centre-based CPEs and garderies. Use the provincial portal to look for home-based care.',
    NL:'Newfoundland and Labrador covers named child-care centres. Search by community, street or centre name. Use the provincial finder for family-home care and current licensing details.',
    YT:'Yukon lists centres and family day homes. Whitehorse includes its neighbourhoods. Age filters match groups explicitly named in each listing; read the exact age wording. Licensed capacity is not current availability.',
    NT:'Northwest Territories listings are marked Open in the official directory. This is a licensing status, not a vacancy. Some home providers publish only their name and community; use the official profile for current details.',
    NU:'Nunavut contacts come from dated regional PDFs. Ages and vacancies are not supplied. Postal boxes are mailing contacts; confirm the care location. Local seven-digit phone numbers use area code 867.',
    SK:'Saskatchewan covers centre listings. Family and group homes and unclassified entries remain in the official provincial finder. A missing infant label means unknown. Ask centres about current openings.',
    PE:'PEI covers a dated review of public centre profiles, including school-age programs. Family homes remain in the official registry. Under 3 matches an explicit under-two or two-year age group. This capture is reviewed manually; check the official profile for changes.'
  };
  // Keep the warning next to the affected results, including cross-province searches.
  const visible = new Set(filtered.map(row => row.source));
  const region = recordMode ? record?.province : province || place?.province;
  const ageScope = region || (visible.size === 1 ? filtered[0]?.province : '');
  const coverage = ageCoverage.get(ageScope);
  const ageNote = $('age-supplied');
  ageNote.hidden = !coverage || coverage.listed === coverage.total;
  ageNote.textContent = ageNote.hidden ? '' : ageScope+' · '+coverage.listed.toLocaleString('en-CA')+
    ' of '+coverage.total.toLocaleString('en-CA')+' listings specify an age group. '+
    ($('age').disabled ? 'Ask providers directly.' : 'Choose an age to see providers with missing details separately.');
  const relevant = data.sources.filter(s => region ? s.id.toUpperCase() === region : !active || visible.has(s.id));
  scope.textContent = messages[region] || '';
  if (filtered.length && (region === 'MB' || region === 'ON')) {
    const phones = filtered.filter(r => r.phone?.trim()).length;
    const emails = filtered.filter(hasEmail).length;
    scope.prepend(el('strong','These results include '+phones.toLocaleString('en-CA')+' with a phone'+
      (emails ? ' and '+emails.toLocaleString('en-CA')+' with email' : '')+'. '));
  }
  for (const s of relevant) {
    const name = s.province_name || s.name;
    const date = (s.checked_at || data.checked_at).slice(0,10);
    let notice;
    if (s.id === 'sk' && s.collection_method === 'service_registry' && (province || active)) {
      const dates = s.earlier_phone_checked_at;
      const contact = dates && s.earlier_phone_count
        ? ' Numbers shown come from the earlier directory checked '+dates.slice(0,10)+'. Confirm the centre name and address when calling.'
        : ' Contact the centre directly to confirm a number.';
      scope.append(el('div','Saskatchewan’s new registry does not display phone numbers.'+contact,'region-alert'));
    }
    if (s.phone_note && s.phone_checked_at && Number.isInteger(s.phone_matches) && (province || active)) {
      if (scope.hasChildNodes()) scope.append(el('br'));
      const warning = s.phone_failed_at ? ' The latest phone check failed on '+s.phone_failed_at.slice(0,10)+'. Earlier numbers remain in use.' : '';
      scope.append(document.createTextNode('Ontario’s finder supplied '+s.phone_matches.toLocaleString('en-CA')+' matching numbers province-wide, checked '+s.phone_checked_at.slice(0,10)+'.'+warning+' '),link('Search Ontario’s finder ↗',s.phone_url));
    }
    if (s.check_status === 'retained') {
      const attempt = s.last_attempt_at ? ' on ' + s.last_attempt_at.slice(0,10) : '';
      notice = name + ' · The latest source check could not complete' + attempt + '. Showing the directory verified ' + date + '. ';
      if (s.check_failed_at === 'directory_moved' || (s.directory_comparison && s.collection_method !== 'gnwt')) notice += 'The NWT directory moved. Confirm listings and fees with the provider. ';
      if (s.check_failed_at === 'interactive_registry') notice += 'Saskatchewan changed its search page. Check the official registry for current centres and contact details. ';
      if (s.check_failed_at === 'short_inventory') notice = name + ' · Showing the directory verified ' + date +
        '. We checked again' + attempt + '. ' + manitobaNotice(s) + ' ';
      if (s.independent_checked_at) notice += 'An independent check confirmed all ' +
        s.record_count.toLocaleString('en-CA') + ' listings and reuse terms on ' + s.independent_checked_at.slice(0,10) + '. ';
      if (s.indexed_review_at) notice += 'Indexed copies matched on review ' + s.indexed_review_at.slice(0,10) + '. ';
      if (s.check_failed_at === 'permission_page') notice += 'The automated check could not read the reuse terms. ';
    } else if (s.id === 'nt' && s.collection_method === 'gnwt' && (province || active)) {
      notice = 'Northwest Territories · Checked every linked program on '+date+'. New government profile IDs replaced the earlier directory. Recheck older shortlist entries before saving a current listing. ';
    } else if (s.refresh_method === 'browser_review') {
      notice = name + ' · Reviewed manually on ' + date + '. Later site builds do not update this date. ';
    } else continue;
    const alert = el('div',notice,'region-alert');
    if (safeURL(s.url)) alert.append(link('Check the official ' + name + ' directory',s.url));
    const comparison = comparisonDetails(s);
    if (comparison) {
      const panel = el('details'), list = el('ul');
      for (const line of comparison.rows) list.append(el('li',line));
      panel.append(el('summary', comparison.title), list, el('p', comparison.note));
      alert.append(panel);
    }
    scope.append(alert);
  }
  if (!active && !province && scope.hasChildNodes()) {
    const affected = relevant.filter(s=>s.check_status==='retained' || s.refresh_method==='browser_review');
    const details = el('details');
    const names = affected.map(s=>s.province_name || s.name);
    details.append(el('summary','Earlier or manually checked listings in '+new Intl.ListFormat('en-CA').format(names)),...scope.childNodes);
    scope.replaceChildren(details);
  }
  scope.hidden = !scope.hasChildNodes();
  $('results').replaceChildren(...filtered.slice(0,limit).map(card));
  const mapped = filtered.filter(hasPoint).length;
  $('show-map').hidden = !mapped;
  $('show-map').setAttribute('aria-describedby','map-status');
  $('map-status').hidden = !filtered.length || recordMode;
  $('map-status').textContent = mapped
    ? mapped.toLocaleString()+' of '+filtered.length.toLocaleString()+' listings have map points.'
    : 'No map points for these results. The directory has no usable public coordinates for these listings. Check the addresses and contacts below.';
  $('more').hidden = filtered.length <= limit;
  if (recordMode) {
    $('status').textContent = record ? 'Provider details' : 'Listing unavailable';
    if (!record) {
      const retry = el('button','Search the directory');
      retry.addEventListener('click',()=>$('reset').click());
      $('results').append(el('p','This link does not match a provider in the current directory.','notice'),retry);
    }
  } else if (!active) {
    $('status').textContent = province ? 'Search a community or browse all listings in '+name+'.' : 'Search a community, postal code or provider name to see matching facilities.';
  } else {
    const description = ageView === 'ask' ? ' with age unconfirmed'
      : ageView === 'openings' ? (filtered.length === 1 ? ' dated opening report' : ' dated opening reports')
      : filtered.length === 1 ? ' matching facility' : ' matching facilities';
    const where = community ? ' in '+$('community').selectedOptions[0].textContent+', '+province
      : place && !conflict ? ' in '+(guideOptions.get(place.key)?.textContent || presentText(place.city, words))+', '+place.province
      : province ? ' in '+name : '';
    const shift = !conflict && province==='ON' && shiftOptions.includes(filters.hours) && hasShiftChart();
    if (shift) {
      const kind = filters.licence === 'agency' ? 'agency ' : filters.licence === 'centre' ? 'centre ' : '';
      $('status').textContent = count+' '+kind+(filtered.length===1 ? 'licence' : 'licences')+
        ' listing '+(filters.hours==='both' ? 'overnight and weekend' : filters.hours)+' care'+where+(savedCount ? ' · '+savedCount+' in your shortlist' : '');
      $('shift-return').hidden = false;
      $('shift-return').href = '?shift='+filters.hours+'#shift-card';
    } else {
      $('status').textContent = count+description+where+(savedCount ? ' · '+savedCount+' in your shortlist' : '');
    }
    if (!filtered.length && !(groups.ask.length && ageView === 'listed')) $('results').append(el('p',conflict
      ? 'That community falls outside the selected location. Clear the community or region filter to search there.'
      : usingShortlist && !Object.keys(saved).length
      ? 'Your shortlist is empty. Search a community and use “Add to shortlist” on a provider.'
      : ageView !== 'listed' && groups.listed.length ? 'Choose Age listed to see other providers with these filters.'
      : 'No listings match this search. Try a nearby community, a shorter postal code or fewer service filters.','notice'));
  }
  if (!mapped) toggleMap(false);
  if (map && !$('map-panel').hidden) renderMap();
}
$('browse-province').addEventListener('click', () => {
  browseProvince = $('province').value;
  updatePublicLink();
  render();
  jumpToResults();
});
const markers = new Map();
let selectedProvider;
function popup(rows) {
  const node = el('div',undefined,'map-contacts');
  if (rows.length > 1) node.append(el('strong',rows.length+' listings at this point'));
  if (new Set(rows.map(r=>r.address)).size > 1) {
    node.append(el('p','Different addresses share this point. Confirm the location before travelling.'));
  }
  if (rows.includes(selectedProvider)) rows = [selectedProvider,...rows.filter(r=>r!==selectedProvider)];
  for (const row of rows) {
    const entry = el('div');
    entry.append(el('strong',presentText(row.name,words)),el('p',presentAddress(row.address,cities,words)));
    if (ageView === 'ask') entry.append(el('p',askLabel(),'age-question'));
    const group = openingGroup(row, $('age').value);
    if (group) entry.append(el('p','Opening reported · '+group,'opening-group'));
    else if ($('age').value && row.vacancy) entry.append(el('p','Check which ages the opening covers'));
    if (row.contact_note) entry.append(el('p',row.contact_note));
    if (vacancyLabel(row)) entry.append(el('p',vacancyLabel(row)));
    entry.append(contactLinks(row));
    node.append(entry);
  }
  return node;
}
function renderMap(focusRow) {
  layer.clearLayers();
  markers.clear();
  const groups = new Map();
  for (const row of filtered) {
    if (!hasPoint(row)) continue;
    const key = row.coordinates.join(',');
    if (!groups.has(key)) groups.set(key,[]);
    groups.get(key).push(row);
  }
  map.invalidateSize();
  for (const [key,rows] of groups) {
    const [lon,lat] = rows[0].coordinates;
    const marker = L.circleMarker([lat,lon],{radius:rows.length>1?9:7,color:'#692143',fillColor:'#f45b46',weight:2,fillOpacity:.7});
    marker.bindPopup(()=>popup(rows),{maxHeight:205,maxWidth:240}).addTo(layer);
    markers.set(key,marker);
  }
  if (focusRow) map.setView(markers.get(focusRow.coordinates.join(',')).getLatLng(),16,{animate:false});
  else map.fitBounds(Array.from(markers.values(),marker=>marker.getLatLng()),{padding:[25,25],maxZoom:13,animate:false});
}
function initMap() {
  map = L.map('map');
  const tiles = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{
    maxZoom:19,attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
  });
  const failed = new Set();
  tiles.on('tileerror',({tile})=>{failed.add(tile); $('tile-warning').hidden=false;});
  tiles.on('tileunload',({tile})=>{failed.delete(tile); $('tile-warning').hidden=!failed.size;});
  tiles.addTo(map);
  layer = L.layerGroup().addTo(map);
}
function toggleMap(open,focusRow) {
  $('map-panel').hidden = !open;
  $('show-map').textContent = open ? 'Hide map' : 'Show map';
  $('show-map').setAttribute('aria-expanded',String(open));
  if (open) {
    if (!map) initMap();
    renderMap(focusRow);
  }
}
function jumpToResults() {
  $('status').focus({preventScroll:true});
  $('status').scrollIntoView({block:'start'});
}
document.querySelector('a[href="#official-directory-list"]').addEventListener('click', () => {
  $('official-directory-list').open = true;
});
$('see-results').addEventListener('click', () => {
  if ($('see-results').dataset.view === 'ask' && ageView === 'listed') $('age-ask').click();
  jumpToResults();
});
$('query').addEventListener('keydown',event => {
  if (event.key === 'Enter' && !event.isComposing && !$('see-results').hidden) {
    event.preventDefault();
    $('see-results').click();
  }
});
$('show-map').addEventListener('click',()=>toggleMap($('map-panel').hidden));
for (const id of ['query','province','community',...serviceParams,'saved-only']) {
  $(id).addEventListener(id === 'query' ? 'input' : 'change', () => {
    const leavingRecord = recordMode;
    recordMode = false;
    if (serviceParams.includes(id)) $('filter-change').hidden = true;
    if (id === 'community' && $('community').value) $('province').value = $('community').selectedOptions[0].dataset.province;
    if (id === 'province') browseProvince = '';
    if (['province','community','age'].includes(id)) ageView = 'listed';
    if (serviceParams.includes(id) && $(id).value && $('province').value) browseProvince = $('province').value;
    if (id === 'province' || id === 'community' || id === 'language') { updateCommunities(); updateServiceCoverage(); }
    if (leavingRecord || ['province','community', ...serviceParams].includes(id)) updatePublicLink();
    limit = config.page_size;
    render();
  });
}
$('reset').addEventListener('click', () => {
  recordMode = false;
  for (const id of ['query','province','community',...serviceParams]) $(id).value = '';
  $('filter-panel').open = false;
  $('place-panel').open = false;
  $('filter-change').hidden = true;
  ageView = 'listed';
  $('saved-only').checked = false;
  browseProvince = '';
  limit = config.page_size;
  updateCommunities();
  updateServiceCoverage();
  updatePublicLink();
  render();
  $('query').focus();
});
$('more').addEventListener('click',()=>{limit+=config.page_size;render();});
$('clear-saved').addEventListener('click',()=>{if(!Object.keys(saved).length || !confirm('Remove every saved provider and all private notes from this device?'))return;saved={};persist();render();});$('export').addEventListener('click',()=>{const blob=new Blob([csv(data.facilities,saved,data.sources)],{type:'text/csv;charset=utf-8'}),url=URL.createObjectURL(blob),a=el('a');a.href=url;a.download='carecompass-shortlist.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
function renderSources() {
  if (Array.isArray(config.official_directories)) {
    const covered = new Set(data.facilities.map(row => row.province));
    const sections = [];
    for (const local of [false, true]) {
      const list = el('ul');
      for (const dir of config.official_directories) {
        if (covered.has(dir.province) !== local || !safeURL(dir.url)) continue;
        const item = el('li');
        item.append(link(dir.name,dir.url));
        if (dir.note) item.append(document.createTextNode(' · '+dir.note));
        list.append(item);
      }
      if (list.children.length) sections.push(el('h3',local ? 'Also searchable in Care Compass' : 'Search these government directories directly'),list);
    }
    $('official-directory-list').hidden = !sections.length;
    $('official-directories').replaceChildren(...sections);
  }
  $('sources').replaceChildren();
  for (const source of data.sources) {
    const section = el('div');
    section.append(el('h3',source.name+' · '+source.record_count.toLocaleString()+' facilities'), el('p',source.coverage),
      el('p','Source edition: '+(source.coverage_date||'Not published')+'. Last source update: '+(source.source_updated||'Not published')+'. '+source.frequency+'.','small'),
      link('Dataset ↗',source.url), document.createTextNode(' · '), link(source.licence,source.licence_url));
    if (source.id === 'ab' && source.inspections) {
      const stats=source.inspections;
      section.append(el('p',source.source_rows.toLocaleString('en-CA')+' source rows · '+stats.program_dates.toLocaleString('en-CA')+
        ' dates across programs · '+stats.undated_rows+' undated rows. Earlier capacities require the same ID, name and full address.'),
        link('Alberta field definitions (PDF)','https://open.alberta.ca/dataset/e4ecb4fa-28b5-4abb-8c32-b2a76d2a6ee0/resource/9c7e79e1-44b1-4f8d-97eb-e906f3165480/download/child-care-information-uc-may-2025.pdf'));
    }
    if (source.id === 'yt') {
      const info = el('p','Care Compass checks daily. Yukon has not specified a publishing schedule. ');
      info.append(link('Open the Yukon child care directory', 'https://yukon.ca/en/education-and-schools/early-childhood-learning-and-programs/find-early-learning-and-child-care-yukoners'));
      section.append(info);
    }
    if (source.phone_note) {
      const phones = el('p',source.phone_note+' ');
      phones.append(link('Find Licensed Child Care',source.phone_url),document.createTextNode(' · '),link('Phone source reuse terms',source.phone_terms));
      section.append(phones);
    }
    if (source.sites_url) {
      const sites = el('p');
      sites.append(document.createTextNode('Contact and map details: '), link(source.sites_name, source.sites_url));
      if (source.sites_source_updated) sites.append(document.createTextNode(' · Updated '+source.sites_source_updated.slice(0,10)));
      section.append(sites);
    }
    section.append(el('p','Directory verified: '+(source.checked_at || data.checked_at)+'.','small'));
    if (source.id === 'bc' && source.collection_method === 'openmaps_wfs') {
      section.append(el('p', 'The province’s usual map service was unavailable at the last successful check. BC OpenMaps supplied the complete Child Care Map directory from the same provincial dataset.'));
    }
    if (source.check_status === 'retained') {
      const note = source.check_failed_at === 'short_inventory'
        ? manitobaNotice(source)
        : source.check_failed_at === 'permission_page'
        ? 'The publisher’s permission page could not be checked. The last fully verified directory is shown.'
        : 'The latest check could not complete. The last verified directory is shown.';
      section.append(el('p', note, 'notice'));
      if (source.independent_checked_at) section.append(el('p', 'Independent download confirmed all listings and reuse terms on ' + source.independent_checked_at.slice(0,10) + '.'));
      if (source.indexed_review_at) section.append(el('p', 'Review on ' + source.indexed_review_at.slice(0,10) + ' matched the listings in indexed copies of the official documents. Copies can lag behind the publisher. The full check date stays unchanged.'));
      if (source.directory_checked_at) section.append(el('p', 'All retained directory entries matched the publisher on ' + source.directory_checked_at.slice(0,10) + '.'));
      if (source.directory_check_result === 'differs') section.append(el('p', 'The latest comparison found changes awaiting a full source check.', 'notice'));
    }
    if (source.refresh_method === 'browser_review') section.append(el('p','Browser-reviewed capture. Automatic builds preserve this review date; check the official registry for subsequent changes.','notice'));
    if (source.attribution) section.append(el('p',source.attribution,'small'));
    for (const doc of source.documents || []) {
      const edition = el('p');
      edition.append(link(doc.region+' contact list',doc.url),document.createTextNode(' · Edition '+doc.edition));
      section.append(edition);
    }
    $('sources').append(section);
  }
  $('sources').append(el('p','Oldest directory check in this capture: '+data.checked_at+'. This check date is not a vacancy update.','small'));
}
renderSources();
render();
if ((location.hash === '#status' || (!location.hash && recordMode)) && !$('see-results').hidden) jumpToResults();
$('shift-return').addEventListener('click',event=>{
  if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey ||
      event.altKey || event.button !== 0) return;
  event.preventDefault();
  const hours = $('hours').value;
  $('reset').click();
  const button = shiftCard.querySelector('[data-shift="'+hours+'"]');
  button.click();
  button.focus({preventScroll:true});
  shiftCard.scrollIntoView({block:'center'});
});

// Honour modified clicks. Ordinary taps can reuse the loaded finder.
shiftCard?.addEventListener('click', event=>{
  const target = event.target.closest('#shift-bars a');
  if (!target || event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey ||
      event.altKey || event.button !== 0 || data !== initialCapture) return;
  event.preventDefault();
  const selection = new URL(target.href).searchParams;
  $('province').value = 'ON';
  $('hours').value = selection.get('hours');
  $('licence').value = selection.get('licence') || '';
  $('province').dispatchEvent(new Event('change'));
  jumpToResults();
});

$('save-capture').addEventListener('click',()=>{const u=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'})),a=el('a');a.href=u;a.download='carecompass-directory-'+data.checked_at.slice(0,10)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);});
function displayDirectory(next) {
  if (recordMode) {
    recordMode = false;
    updatePublicLink();
  }
  data = next;
  limit = config.page_size;
  updateCaptureCoverage();
  updateCommunities();
  updateServiceCoverage();
  ageView = 'listed';
  renderSources();
  render();
  const archived = data !== initialCapture;
  $('archive').hidden = !archived;
  $('archive-description').textContent = archived
    ? 'Saved directory · Oldest check '+data.checked_at.slice(0,10)+'. Details may have changed.' : '';
  updatePublicLink();
}

$('restore-directory').addEventListener('click', () => {
  displayDirectory(initialCapture);
  $('storage-status').textContent = '';
  $('capture-feedback').textContent = 'Showing the published directory.';
  $('query').focus();
});
$('open-capture').addEventListener('change',async()=>{
  const picker = $('open-capture'), file = picker.files[0];
  if (!file) return;
  picker.disabled = true;
  const previous = data;
  try {
    if (file.size > 64000000) throw Error('The directory file is too large.');
    const next = JSON.parse(await file.text());
    validateCapture(next, initialCapture);
    await verifyHistoryDigest(next);
    displayDirectory(next);
    $('storage-status').textContent = 'Viewing saved capture from '+data.checked_at+'. Its original dates and coverage are preserved.';
    $('capture-feedback').textContent = 'Opened '+next.facilities.length.toLocaleString('en-CA')+' listings. Return to the published directory above the search box.';
  } catch (error) {
    const reason = error instanceof SyntaxError ? 'The file is not valid JSON.'
      : data === previous ? error.message : 'The file could not be displayed.';
    if (data !== previous) displayDirectory(previous);
    $('capture-feedback').textContent = reason+' The previous directory is still open.';
  } finally {
    picker.value = '';
    picker.disabled = false;
  }
});

} catch {
  document.querySelector('main').classList.remove('awaiting-search');
  $('browse-regions').hidden=true;
  $('status').textContent='The published directory could not load. Reload the page or open an official directory below.';
}
