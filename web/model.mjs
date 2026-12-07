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
  const hay=fold([row.name,row.source_name,row.address,row.city,row.postal].join(' '));
  const inCommunity = !filters.community || row.province.toLowerCase() + '-' + localityKey(row.city) === filters.community;
  return (!filters.language || offersLanguage(row, filters.language)) && inCommunity && (!q||hay.includes(q))&&(!filters.province||row.province===filters.province)&&(!filters.age||row.ages[filters.age]===true)&&(!filters.program||row.programs[filters.program]===true)&&(!filters.hours||row.operating[filters.hours]===true)&&(!filters.vacancy||filters.vacancy==='reported'&&row.vacancy===true||filters.vacancy==='unmarked'&&row.vacancy===false||filters.vacancy==='unknown'&&row.vacancy==null)&&(!filters.saved||filters.saved.includes(row.id));
}
export function loadSaved(storage){try{const data=JSON.parse(storage.getItem(STORAGE_KEY)||'{}');return data&&typeof data==='object'&&!Array.isArray(data)?Object.fromEntries(Object.entries(data).filter(([id,v])=>/^[a-z]{2}-[\w-]+$/.test(id)&&v&&typeof v==='object').map(([id,v])=>[id,{status:String(v.status||'To contact').slice(0,80),note:String(v.note||'').slice(0,3000),updated:String(v.updated||'')}])):{};}catch{return {};}}
export function saveEntries(storage,entries){try{storage.setItem(STORAGE_KEY,JSON.stringify(entries));return true;}catch{return false;}}
export function csv(rows,saved,sources=[]) {
  const quote=v=>'"'+String(v??'').replace(/^[\s]*[=+@-]/,"'$&").replaceAll('"','""')+'"';
  const on=sources.find(s=>s.id==='on');
  const credit=on?.phone_credit ? on.phone_credit+' Checked '+on.phone_checked_at.slice(0,10)+'. '+on.phone_terms : '';
  return [['Name','Province or territory','Address','Phone','Contact status','Private note','Email','Official lookup','Ontario phone source'],
    ...rows.filter(r=>saved[r.id]).map(r=>[r.name,r.province,r.address,r.phone,saved[r.id].status,saved[r.id].note,
      hasEmail(r) ? r.email : '',safeURL(r.official_url)||'',r.source==='on' && r.phone ? credit : ''])]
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
