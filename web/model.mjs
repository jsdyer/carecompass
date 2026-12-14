export const STORAGE_KEY='coolcode:carecompass:shortlist';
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
export function matches(row,filters){
  if (filters.contact === 'phone' && !row.phone?.trim()) return false;
  if (filters.contact === 'email' && !hasEmail(row)) return false;
  const fold = value => value.normalize('NFKD').replace(/\p{M}+/gu, '').toLowerCase().replaceAll('ı', 'i').replace(/[\s\p{P}]+/gu,'');
  const q=fold(filters.q || '');
  const hay=q && fold([row.name,row.source_name,row.address,row.city,row.postal].join(' '));
  const inCommunity = !filters.community || row.province.toLowerCase() + '-' + localityKey(row.city) === filters.community;
  return (!filters.language || offersLanguage(row, filters.language)) && inCommunity && (!q||hay.includes(q))&&(!filters.province||row.province===filters.province)&&(!filters.age||row.ages[filters.age]===true)&&(!filters.program||row.programs[filters.program]===true)&&(!filters.hours||row.operating[filters.hours]===true)&&(!filters.vacancy||filters.vacancy==='reported'&&row.vacancy===true||filters.vacancy==='unmarked'&&row.vacancy===false||filters.vacancy==='unknown'&&row.vacancy==null)&&(!filters.saved||filters.saved.includes(row.id));
}
// Missing groups are leads to check, never positive search matches. Broad
// under-three data can rule out an infant/toddler lead but cannot confirm it.
function ageFit(row, age) {
  if (!age || row.ages[age] === true) return 0;
  if (row.ages[age] != null) return 2;
  if (['infant','toddler'].includes(age) && row.ages.under36 === false) return 2;
  return 1;
}

// A facility may mark an opening for a different group. The B.C. school
// vacancy field in this capture covers Grade 1 to age 12, not kindergarten.
export function openingGroup(row, age) {
  if (row.province !== 'BC' || !age || row.ages[age] !== true ||
      row.vacancy !== true || !validDay(row.vacancy_updated)) return '';
  const flags = row.vacancy_by_age || {};
  if (age === 'under36' && flags.under36 === true) return 'Under 3 years';
  if (age === 'school' && flags.school === true) return 'Grade 1 to age 12';
  if (age === 'preschool') {
    return [flags.preschool === true && 'Ages 3 to 5',
      flags.licensed_preschool === true && 'Licensed preschool'].filter(Boolean).join(' · ');
  }
  return '';
}

export function ageResults(rows, filters) {
  const {age, ...others} = filters;
  const groups = {listed:[], ask:[], openings:[]};
  for (const row of rows) {
    if (!matches(row, others)) continue;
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
export function validDay(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d\d-\d\d$/.test(value)) return '';
  const parsed = new Date(value+'T00:00:00Z');
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0,10) === value ? value : '';
}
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
  return [['Name','Province or territory','Address','Phone','Contact status','Private note','Email','Official lookup','Ontario phone source','Recorded outcome','Date recorded','Follow up'],
    ...rows.filter(r=>saved[r.id]).map(r=>[r.name,r.province,r.address,r.phone,saved[r.id].status,saved[r.id].note,
      hasEmail(r) ? r.email : '',safeURL(r.official_url)||'',r.source==='on' && r.phone ? credit : '',
      saved[r.id].reply,saved[r.id].replyDate,saved[r.id].followUp])]
    .map(row=>row.map(quote).join(',')).join('\r\n');
}

// Counts cover the whole filtered list, including cards beyond the first page.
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
