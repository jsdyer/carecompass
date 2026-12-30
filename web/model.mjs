export {validDay,openingGroup};
import {readSnapshot,validateHistories,validDay,openingGroup} from './changes.mjs';
export const STORAGE_KEY='coolcode:carecompass:shortlist';
// Ontario only offers a general search. Never include a saved name or address in this URL.
const ONTARIO_FINDER='https://www.earlyyears.edu.gov.on.ca/LCCWWeb/childcare/search.xhtml?lang=en&redirect=false';
export function ontarioCapacityLookup(row) {
  return row.province==='ON' && row.type==='Child Care Centre' && row.capacity==null ? ONTARIO_FINDER : '';
}
export const ONTARIO_ROOM_NOTE='A room’s primary and alternate capacities cover different age groups. Don’t add the two limits. Ask the centre which group uses the room now and whether it has openings.';

// Legacy NWT profiles now redirect to the education homepage. Keep the old
// evidence and identifiers intact, but send readers to the current directory.
export function providerLookup(row) {
  if (row.province==='ON') return ONTARIO_FINDER;
  const url=safeURL(row.official_url);
  return row.province==='NT' && url?.startsWith('https://www.ece.gov.nt.ca/en/')
    ? 'https://gnwt.ca/elcc/licensed-programs' : url;
}
export function safeURL(value){try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)&&!u.username&&!u.password?u.href:'';}catch{return '';}}
export function localityKey(value) {
  return String(value || '').trim().replace(/,\s*(?:(?:AB|BC|MB|NB|NL|NS|NT|NU|ON|PE|QC|SK|YT)\.?)?\s*$/i, '')
    .normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replaceAll('ı', 'i')
    .replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
}
const alphabetical = new Intl.Collator('en-CA', {sensitivity:'base', numeric:true});
const sortKey = name => String(name || '').replace(/^[^\p{L}\p{N}]+/u, '');
export function compareProviders(a, b) {
  return alphabetical.compare(sortKey(a.name), sortKey(b.name)) || alphabetical.compare(a.city, b.city) || a.id.localeCompare(b.id);
}
export function presentText(text, words) {
  const value = String(text || '');
  if (!value || value !== value.toUpperCase()) return value;
  return value.replace(/[\p{L}\p{M}]+(?:[’'ʼ-][\p{L}\p{M}]+)*/gu, token => Object.hasOwn(words, token) ? words[token] : token);
}
export function presentAddress(address, cities, words) {
  return String(address || '').split(',').map(part => {
    const value = part.trim();
    if (value === value.toUpperCase() && cities.has(value)) return cities.get(value);
    return presentText(value, words).replace(/\b([A-Z]\d[A-Z])\s?(\d[A-Z]\d)\b/gi, (_, a, b) => a.toUpperCase()+' '+b.toUpperCase());
  }).join(', ');
}
export function phoneContact(input) {
  const raw = String(input || '').trim();
  const match = raw.match(/^(?:\+?1[\s.()-]*)?\(?([2-9]\d{2})\)?[ .-]*([2-9]\d{2})[ .-]*(\d{4})(?:\s*[,;]?\s*(?:ext(?:ension)?|x|poste|#)[.=:]?\s*(\d{1,9}))?$/i);
  if (!match) return {label:raw, href:''};
  const [, area, exchange, number, ext] = match;
  return {label:'('+area+') '+exchange+'-'+number+(ext?' ext. '+ext:''),
    href:'tel:+1'+area+exchange+number+(ext?';ext='+ext:'')};
}
export function phoneParts(value) {
  const raw = String(value || '').trim();
  const complete = phoneContact(raw);
  if (complete.href) return [complete];
  const numbers = /(?<!\d)(?:\+?1[ .()-]*)?\(?[2-9]\d{2}\)?[ .-]*[2-9]\d{2}[ .-]*\d{4}(?:\s*[,;]?\s*(?:ext(?:ension)?|poste|x|#)[.=:]?\s*\d{1,9})?(?!\d)/gi;
  const parts = [];
  let end = 0;
  for (const match of raw.matchAll(numbers)) {
    if (match.index > end) parts.push({label:raw.slice(end,match.index),href:''});
    parts.push(phoneContact(match[0]));
    end = match.index + match[0].length;
  }
  if (end < raw.length) parts.push({label:raw.slice(end),href:''});
  return parts;
}
export function offersLanguage(row, language) {
  if (!['NB', 'ON', 'MB', 'PE', 'SK'].includes(row.province)) return false;
  const values = String(row.languages || '').toLowerCase().split(',').map(value => value.trim());
  const english = values.includes('english') || values.includes('bilingual');
  const french = values.includes('french') || values.includes('bilingual');
  return language === 'bilingual' ? english && french : language === 'english' ? english : language === 'french' && french;
}
const reportDate = new Intl.DateTimeFormat('en-CA', {year:'numeric',month:'short',day:'numeric',timeZone:'UTC'});
export function vacancyLabel(row) {
  if (typeof row.vacancy !== 'boolean') return '';
  const source = row.province === 'BC' ? 'B.C. directory' : 'provincial directory';
  const status = row.vacancy ? 'Opening indicated in the '+source : 'No opening marked in the '+source;
  const stamp = String(row.vacancy_updated || '');
  if (!/^\d{4}-\d{2}-\d{2}$/.test(stamp)) return status;
  const time = new Date(stamp+'T00:00:00Z');
  if (!Number.isFinite(time.getTime()) || time.toISOString().slice(0,10) !== stamp) return status;
  return status+' · Vacancy information dated '+reportDate.format(time);
}
export function hasEmail(row) {
  return /^[^\s<>@?]+@[^\s<>@?]+\.[^\s<>@?]+$/.test(row.email || '');
}
const foldSearch = value => value.normalize('NFKD').replace(/\p{M}+/gu, '')
  .toLowerCase().replaceAll('ı', 'i').replace(/[\s\p{P}]+/gu,'');
const searchText = row => foldSearch([row.name,row.source_name,row.address,row.city,row.postal].join(' '));
const communityKey = row => row.province.toLowerCase() + '-' + localityKey(row.city);

// One index per immutable directory. Keep normalized text out of the export,
// and never reuse fields from another capture with the same provider IDs.
export function searchIndex(rows) {
  const index = new WeakMap();
  // Community, age and service searches don't require normalizing every
  // provider name and address. Cache those only when a text search needs them.
  for (const row of rows) index.set(row,{key:communityKey(row)});
  return index;
}

function providerFilter(filters, index) {
  const postal = postalSearch(filters.q);
  const q = !postal && foldSearch(filters.q || '');
  const saved = filters.saved && new Set(filters.saved);
  return row => {
    if (filters.province && row.province !== filters.province) return false;
    if (filters.licence && (row.province !== 'ON' ||
        !(filters.licence === 'agency' && row.type === 'Home child care agency (office)' ||
          filters.licence === 'centre' && row.type === 'Child Care Centre'))) return false;
    if (saved && !saved.has(row.id)) return false;
    if (filters.contact === 'phone' && !row.phone?.trim()) return false;
    if (filters.contact === 'email' && !hasEmail(row)) return false;
    const entry = index?.get(row);
    // An area such as C1A can also occur inside an unrelated postal code.
    if (postal && !(entry ? entry.postal ??= postalSearch(row.postal) : postalSearch(row.postal)).startsWith(postal)) return false;
    if (q && !(entry ? entry.text ??= searchText(row) : searchText(row)).includes(q)) return false;
    if (filters.community && (entry?.key ?? communityKey(row)) !== filters.community) return false;
    return (!filters.language || offersLanguage(row,filters.language)) &&
      (!filters.age || row.ages[filters.age] === true) &&
      (!filters.program || row.programs[filters.program] === true) &&
      (!filters.hours || (filters.hours === 'both'
        ? row.operating.overnight === true && row.operating.weekend === true
        : row.operating[filters.hours] === true)) &&
      (!filters.vacancy || filters.vacancy==='reported' && row.vacancy===true ||
        filters.vacancy==='unmarked' && row.vacancy===false || filters.vacancy==='unknown' && row.vacancy==null);
  };
}
export function matches(row, filters) {
  return providerFilter(filters)(row);
}
// Missing groups are leads to check, never positive search matches. Broad
// under-three data can rule out an infant/toddler lead but cannot confirm it.
function ageFit(row, age) {
  if (!age || row.ages[age] === true) return 0;
  if (row.ages[age] != null) return 2;
  if (['infant','toddler'].includes(age) && row.ages.under36 === false) return 2;
  return 1;
}

export function ageResults(rows, filters, index) {
  const {age, ...others} = filters;
  const include = providerFilter(others,index);
  const groups = {listed:[], ask:[], openings:[]};
  for (const row of rows) {
    if (!include(row)) continue;
    const fit = ageFit(row, age);
    if (fit === 0) {
      groups.listed.push(row);
      if (openingGroup(row, age)) groups.openings.push(row);
    } else if (fit === 1) groups.ask.push(row);
  }
  groups.openings.sort((a,b) => b.vacancy_updated.localeCompare(a.vacancy_updated));
  return groups;
}
export const replyOptions = ['Opening confirmed', 'No space', 'Waitlist only', 'No reply', 'Check again'];
export function localDay(now=new Date()) {
  return new Date(now.getTime()-now.getTimezoneOffset()*60000).toISOString().slice(0,10);
}
export function vacancyDays(row, today) {
  const date = validDay(row.vacancy_updated);
  if (!date || typeof row.vacancy !== 'boolean' || date > today) return null;
  return (Date.parse(today)-Date.parse(date))/86400000;
}

// Keep every saved facility. Similar names and shared phone numbers never
// merge outcomes, and ambiguous numbers or different extensions stay apart.
export function callGroups(rows, age, today) {
  const ranked = rows.map(row => {
    const fit = ageFit(row, age);
    const phone = phoneContact(row.phone);
    const reach = phone.href ? 0 : row.phone?.trim() || hasEmail(row) ? 1 : 2;
    return {row, ageFit:fit, phone, reach, days:vacancyDays(row,today)};
  }).sort((a,b) => a.ageFit - b.ageFit || a.reach - b.reach ||
    (a.days ?? Infinity) - (b.days ?? Infinity) || compareProviders(a.row,b.row));
  const groups = new Map();
  for (const entry of ranked) {
    const key = entry.phone.href || entry;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(entry);
  }
  return [...groups.values()];
}

export function followUps(rows, saved) {
  return rows.filter(row=>validDay(saved[row.id]?.followUp)).sort((a,b)=>
    saved[a.id].followUp.localeCompare(saved[b.id].followUp) || compareProviders(a,b));
}

export function inquiry(age, month) {
  const group = age ? ' for the '+age+' group' : '';
  const start = validDay(month+'-01')
    ? ' starting in '+new Intl.DateTimeFormat('en-CA',{month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(month+'-01T00:00:00Z'))
    : '';
  return 'Hello, I’m looking for child care'+group+start+'. Do you have space or a waitlist? Could you share your hours, monthly fees, extra charges and how to apply? Thank you.';
}

export function loadSaved(storage) {
  try {
    const data = JSON.parse(storage.getItem(STORAGE_KEY)||'{}');
    if (!data || typeof data !== 'object' || Array.isArray(data)) return {};
    return Object.fromEntries(Object.entries(data)
      .filter(([id,v])=>/^[a-z]{2}-[\w-]+$/.test(id) && v && typeof v==='object' && !Array.isArray(v))
      .map(([id,v])=>[id,{
        ...readSnapshot(v.baseline),
        status:String(v.status||'To contact').slice(0,80),
        note:String(v.note||'').slice(0,3000),
        updated:String(v.updated||''),
        reply:replyOptions.includes(v.reply) ? v.reply : '',
        replyDate:replyOptions.includes(v.reply) ? validDay(v.replyDate) : '',
        followUp:validDay(v.followUp)
      }]));
  } catch { return {}; }
}
export function saveEntries(storage,entries){try{storage.setItem(STORAGE_KEY,JSON.stringify(entries));return true;}catch{return false;}}
export function csv(rows,saved,sources=[]) {
  const quote=v=>'"'+String(v??'').replace(/^[\s]*[=+@-]/,"'$&").replaceAll('"','""')+'"';
  const on=sources.find(s=>s.id==='on');
  const credit=on?.phone_credit ? on.phone_credit+' Checked '+on.phone_checked_at.slice(0,10)+'. '+on.phone_terms : '';
  return [['Name','Province or territory','Address','Phone','Contact status','Private note','Email','Official lookup','Ontario phone source','Recorded outcome','Date recorded','Follow up','Earlier phone check (UTC)','Contact note'],
    ...rows.filter(r=>saved[r.id]).map(r=>[r.name,r.province,r.address,r.phone,saved[r.id].status,saved[r.id].note,
      hasEmail(r) ? r.email : '',providerLookup(r)||'',r.source==='on' && r.phone ? credit : '',
      saved[r.id].reply,saved[r.id].replyDate,saved[r.id].followUp,
      r.phone && r.source==='sk' ? r.phone_checked_at?.slice(0,10) : '',r.contact_note||''])]
    .map(row=>row.map(quote).join(',')).join('\r\n');
}

// Counts cover the whole filtered list, including cards beyond the first page.
export function latestOpening(rows, today=localDay()) {
  let newest = '';
  for (const row of rows) {
    if (row.vacancy === true && vacancyDays(row,today) !== null && row.vacancy_updated > newest)
      newest = row.vacancy_updated;
  }
  return newest;
}

export function contactCounts(rows) {
  const totals = {phone:0, email:0, reported:0, unknown:0};
  for (const row of rows) {
    if (row.phone?.trim()) totals.phone++;
    if (hasEmail(row)) totals.email++;
    if (row.vacancy === true) totals.reported++;
    else if (typeof row.vacancy !== 'boolean') totals.unknown++;
  }
  return totals;
}

export function comparisonDetails(source) {
  const number = n => n.toLocaleString('en-CA');
  if (source.id === 'mb' && source.check_failed_at === 'short_inventory') {
    const groups = source.finder_groups;
    const counts = source.finder_comparison;
    if (!Array.isArray(groups) || !groups.length || groups.length > 20 ||
        !groups.every(g => typeof g?.type === 'string' && g.type && Number.isSafeInteger(g.saved) &&
          Number.isSafeInteger(g.matched) && g.saved > 0 && g.matched >= 0 && g.matched <= g.saved) ||
        new Set(groups.map(g => g.type)).size !== groups.length ||
        groups.reduce((s,g)=>s+g.saved,0) !== source.record_count ||
        groups.reduce((s,g)=>s+g.matched,0) !== counts?.matched ||
        ![counts.reported,counts.open].every(Number.isSafeInteger) ||
        counts.open > counts.reported || counts.matched > counts.open) return null;
    return {title:'Compare earlier listings by type',
      rows:groups.map(g => g.type + ' · ' + number(g.matched) + ' of ' + number(g.saved) + ' matched'),
      note:'The finder returned ' + number(counts.reported) + ' listings. We compared operating facility numbers with each earlier group. A match cannot confirm contact details or openings.'};
  }
  const c = source.directory_comparison;
  if (source.id !== 'nt' || !c || typeof c.reviewed_at !== 'string' || !validDay(c.reviewed_at.slice(0,10)) ||
      ![c.reported,c.distinct,c.locations,c.location_distinct,c.shared].every(Number.isSafeInteger) ||
      Math.min(c.distinct,c.locations,c.location_distinct) < 1 || c.shared < 0 ||
      c.shared > Math.min(c.distinct,c.location_distinct) ||
      Math.max(c.distinct,c.location_distinct,c.locations) > c.reported) return null;
  return {title:'Check the new NWT directory counts',
    rows:['All results · ' + number(c.distinct) + ' distinct profile links in ' + number(c.reported) + ' rows',
      number(c.locations) + ' location searches · ' + number(c.location_distinct) + ' distinct links in ' + number(c.reported) + ' rows',
      number(c.shared) + ' links appeared in both searches'],
    note:source.collection_method === 'gnwt' && source.check_status === 'verified'
      ? 'Checked '+c.reviewed_at.slice(0,10)+'. After removing duplicates and checking any gaps by program type, we verified all '+number(c.reported)+' distinct profiles. '+number(source.record_count)+' were marked Open. This describes licensing status only.'
      : 'Reviewed ' + c.reviewed_at.slice(0,10) + '. These counts describe links. The ' +
      number(source.record_count) + ' earlier listings keep their original verification date. Confirm operating status with the provider.'};
}

export function manitobaNotice(source) {
  const {reported, open, matched} = source.finder_comparison || {};
  const total = source.record_count;
  const message = 'The list of matches with the earlier directory was unusually short. ';
  if (![reported, open, matched, total].every(Number.isSafeInteger) ||
      reported < 1 || total < 1 || matched < 0 || matched > total || matched > open || open > reported)
    return message + 'Confirm the listing with Manitoba before relying on it.';
  return message + matched.toLocaleString('en-CA') + ' of the ' + total.toLocaleString('en-CA') +
    ' earlier Manitoba listings still appeared as operating. A missing listing does not mean the provider closed. Check with the provider.';
}

export function validateCapture(data, published) {
  const stamp = value => typeof value === 'string' && validDay(value.slice(0,10)) && Number.isFinite(Date.parse(value));
  const flag = value => value === null || typeof value === 'boolean';
  const flags = value => value && typeof value === 'object' && !Array.isArray(value) && Object.values(value).every(flag);
  if (data?.schema !== 1 || !stamp(data.checked_at) || !Array.isArray(data.facilities) ||
      !data.facilities.length || data.facilities.length > 100000 || !Array.isArray(data.sources) || !data.sources.length)
    throw Error('Choose a complete Care Compass directory JSON.');
  if (data.record_count !== undefined && data.record_count !== data.facilities.length)
    throw Error('The directory total does not match the number of listings.');
  const counts = new Map();
  for (const source of data.sources) {
    if (typeof source?.id !== 'string' || !/^[a-z]{2}$/.test(source.id) || counts.has(source.id) ||
        !Number.isInteger(source.record_count) || source.record_count < 0 ||
        !stamp(source.checked_at ?? data.checked_at) || (source.phone_credit && !stamp(source.phone_checked_at)))
      throw Error('A directory source is incomplete or repeated.');
    counts.set(source.id, 0);
  }
  const registry = data.sources.find(s=>s.id==='sk' && s.collection_method==='service_registry');
  let carried = 0;
  const ids = new Set();
  for (const row of data.facilities) {
    if (!counts.has(row?.source) || row.source.toUpperCase() !== row.province ||
        typeof row.id !== 'string' || !/^[a-z]{2}-[\w-]+$/.test(row.id) || !row.id.startsWith(row.source+'-'))
      throw Error('A listing does not match its directory source.');
    if (ids.has(row.id)) throw Error('The same listing ID appears more than once.');
    ids.add(row.id);
    counts.set(row.source, counts.get(row.source)+1);
    if (registry && row.source==='sk' && row.phone) {
      if (!stamp(row.phone_checked_at) || row.phone_checked_at !== registry.earlier_phone_checked_at ||
          Date.parse(row.phone_checked_at) > Date.parse(registry.checked_at ?? data.checked_at) ||
          !row.contact_note?.trim())
        throw Error('A Saskatchewan phone is missing its earlier directory date or note.');
      carried++;
    }
    if (typeof row.name !== 'string' || !row.name.trim() || !Array.isArray(row.inspection_dates) ||
        !flags(row.ages) || !flags(row.programs) || !flags(row.operating) ||
        (row.vacancy != null && !flag(row.vacancy)) || (row.vacancy_by_age && !flags(row.vacancy_by_age)) ||
        ['phone','email','city','address','languages','type'].some(k=>row[k]!=null && typeof row[k]!=='string'))
      throw Error('A listing contains missing or invalid details.');
  }
  for (const source of data.sources) {
    if (counts.get(source.id) !== source.record_count)
      throw Error('The '+source.id.toUpperCase()+' listing count does not match its directory total.');
  }
  if (registry && registry.earlier_phone_count !== carried)
    throw Error('Earlier Saskatchewan phone count does not match the imported listings.');
  validateHistories(data);
  if (published) checkReassignedContacts(published.facilities, data.facilities, ids);
}

// Mirror the collector's narrow identity check for older visitor files. A move,
// renaming or shared location is insufficient evidence of an ID swap.
function checkReassignedContacts(current, archive, archiveIDs) {
  const unique = rows => {
    const owners = new Map();
    for (const row of rows) {
      const parts = [row.name, row.city, row.address].map(v=>v?.trim().toLowerCase());
      if (!parts.every(Boolean) || row.location_withheld) continue;
      const identity = JSON.stringify([row.source, ...parts]);
      owners.set(identity, owners.has(identity) ? null : row.id);
    }
    return owners;
  };
  const publishedIDs = new Set(current.map(row=>row.id));
  const publishedOwners = unique(current);
  for (const [identity, oldID] of unique(archive)) {
    const currentID = publishedOwners.get(identity);
    if (currentID && oldID && currentID !== oldID && publishedIDs.has(oldID) && archiveIDs.has(currentID))
      throw Error('A provider and its address changed listing IDs. This could mix up saved contacts.');
  }
}

// Only treat a complete Canadian code or its three-character area as postal
// intent. Keep ordinary community, street and provider searches independent.
export function postalSearch(value) {
  const code = (value || '').toUpperCase().replace(/[\s-]+/g,'');
  return /^[ABCEGHJKLMNPRSTVXY]\d[ABCEGHJKLMNPRSTVWXYZ](?:\d[ABCEGHJKLMNPRSTVWXYZ]\d)?$/.test(code) ? code : '';
}
export function postalCoverage(rows, province, length) {
  const byRegion = new Map();
  let total = 0, covered = 0;
  for (const row of rows) {
    if (province && row.province !== province) continue;
    total++;
    const hasCode = postalSearch(row.postal).length >= length;
    if (hasCode) covered++;
    byRegion.set(row.province, byRegion.get(row.province) || hasCode);
  }
  const missing = [...byRegion.keys()].filter(region => !byRegion.get(region)).sort();
  return {total,covered,missing};
}
