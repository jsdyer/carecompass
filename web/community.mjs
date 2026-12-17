import {localityKey} from './model.mjs';

// Derive the destination from published places only. Never forward search text.
function townKey(code,city) {
  if(!/^[A-Z]{2}$/.test(code) || typeof city!=='string' || !/^[\p{L}\p{M} .’'ʼ,-]{2,100}$/u.test(city)) return '';
  const name=city.trim().normalize('NFD').replace(/\p{M}/gu,'').toUpperCase()
    .replace(/[’ʼ]/g,"'").replace(/\s+/g,' ').replace(new RegExp(', ?'+code+'\\.?$'),'').replace(/,$/,'');
  return name && !name.includes(',') ? code+'|'+name : '';
}
export function directoryIndex(pairs) {
  const index=new Map();
  for(const [code,city] of pairs) {
    const key=townKey(code,city);
    if(!key || city.includes(',')) continue;
    const place={province:code,community:city};
    if(!index.has(key)) index.set(key,place);
    else {
      const previous=index.get(key);
      if(!previous) continue;
      // Only merge names that the receiving filter treats as equivalent.
      const fold=s=>s.normalize('NFD').replace(/\p{M}/gu,'').toUpperCase();
      if(fold(previous.community)!==fold(city)) index.set(key,null);
      else if(previous.community===previous.community.toUpperCase() && /[a-z]/.test(city)) index.set(key,place);
    }
  }
  return index;
}
export function oneTown(rows,query='') {
  if(!rows.length) return '';
  const key=townKey(rows[0].province,rows[0].city);
  if(key && rows.every(r=>townKey(r.province,r.city)===key)) return key;
  // An exact community search can also return nearby places sharing a board
  // or provider name. Keep only a unique published town with that exact name.
  if(!query.trim()) return '';
  const places=new Set();
  for(const r of rows) {
    const place=townKey(r.province,r.city);
    if(place && place===townKey(r.province,query)) places.add(place);
  }
  return places.size===1 ? [...places][0] : '';
}
// The child-care filter groups some punctuation variants. A school directory
// can list those separately. Offer exact, published destinations only.
export function schoolKeys(rows,query,selection='') {
  if (!selection) return [oneTown(rows,query)].filter(Boolean);
  const keys=new Set();
  for (const {province,city} of rows) {
    if (province.toLowerCase()+'-'+localityKey(city)!==selection) return [];
    const key=townKey(province,city);
    if (key) keys.add(key);
  }
  return [...keys].sort();
}
let towns;
export function showTownLink(box,rows,query,selection) {
  const keys=schoolKeys(rows,query,selection);
  const key=keys.join(';');
  box.hidden=true;
  box.replaceChildren();
  box.dataset.place=key;
  if(!key) return;
  towns ??= fetch('/schoolcompass/data/communities.json',{credentials:'omit',referrerPolicy:'no-referrer'})
    .then(r=>r.ok?r.json():[]).then(directoryIndex).catch(()=>new Map());
  towns.then(index=>{
    if (box.dataset.place!==key) return;
    const targets=keys.map(k=>index.get(k)).filter(Boolean);
    if (!targets.length) return;
    const links=targets.map(target=>{
      const city=target.community===target.community.toUpperCase()
        ? target.community.toLowerCase().replace(/(^|[ -])\p{L}/gu,s=>s.toUpperCase()) : target.community;
      const a=document.createElement('a');
      a.href='https://coolcode.ca/schoolcompass/?'+new URLSearchParams(target);
      a.referrerPolicy='no-referrer';
      a.textContent=targets.length===1 ? 'Find schools in '+city+', '+target.province+' →' : city+', '+target.province+' →';
      return a;
    });
    box.replaceChildren();
    if (links.length>1) box.append('School Compass lists separate names. Check each one. ');
    links.forEach((a,i)=>{ if(i) box.append(' · '); box.append(a); });
    box.hidden=false;
  });
}

// Match locality labels only. A provider name or postal fragment can match the
// broad search but must never turn into a saved address or a shared URL.
export function publishedPlaces(rows) {
  const places=new Map();
  for(const {province,city} of rows) {
    if(!townKey(province,city) || city.includes(',')) continue;
    const slug=localityKey(city);
    if(!slug) continue;
    const key=province.toLowerCase()+'-'+slug;
    const current=places.get(key);
    if(!current || current.city===current.city.toUpperCase() && city!==city.toUpperCase()) {
      places.set(key,{province,city,slug,key});
    }
  }
  return [...places.values()];
}
export function placeOptions(places, query, province='') {
  const term=localityKey(query);
  if(term.length<2 || /[^\p{L}\p{M} .’'ʼ-]/u.test(query)) return [];
  return places.filter(p=>(!province || p.province===province) &&
      (p.slug.startsWith(term)||p.slug.includes('-'+term)))
    .sort((a,b)=> Number(b.slug===term)-Number(a.slug===term) ||
      Number(b.slug.startsWith(term))-Number(a.slug.startsWith(term)) ||
      a.slug.localeCompare(b.slug) || a.province.localeCompare(b.province)).slice(0,3);
}
