// The shortlist stays on this device. No provider names, notes or IDs in links.
const day = value => new Date(value+'T00:00:00Z').toLocaleDateString('en-CA',
  {year:'numeric',month:'short',day:'numeric',timeZone:'UTC'});
const dates = n => n+(n===1?' date':' dates');
const identity = row => JSON.stringify([row.name,row.address]);
const capacity = n => Number.isInteger(n) && n>=0;
const el = (tag,text,cls) => {
  const node=document.createElement(tag);
  node.textContent=text || '';
  if (cls) node.className=cls;
  return node;
};

export function snapshot(row, source) {
  if (!source || (!row.ab_history && !capacity(row.capacity)) || row.location_withheld ||
      !row.address || (row.source==='qc' && row.source_rows>1)) return {};
  return {baseline:{identity:identity(row),capacity:row.capacity,
    checked:source.checked_at.slice(0,10),edition:source.inspections?.end || ''}};
}

export function readSnapshot(base, validDay) {
  if (!base || typeof base.identity!=='string' || base.identity.length>2000 ||
      !(base.capacity===null || capacity(base.capacity)) || !validDay(base.checked) ||
      !(base.edition==='' || validDay(base.edition))) return {};
  return {baseline:{identity:base.identity, capacity:base.capacity, checked:base.checked, edition:base.edition}};
}

// Ignore the previous edition's overlapping inspection window. Count dates only,
// retaining each distinct reason, finding and action plus repeated identical rows.
export function timeline(history) {
  const groups = new Map();
  for (const [date,reason,finding,action,remedy] of history) {
    if (!date) continue;
    if (!groups.has(date)) groups.set(date,{date,reasons:new Map(),hasFinding:false});
    const group=groups.get(date);
    if (!group.reasons.has(reason)) group.reasons.set(reason,new Map());
    const items=group.reasons.get(reason);
    if (!finding) continue;
    group.hasFinding=true;
    const key=JSON.stringify([finding,action,remedy]);
    if (!items.has(key)) items.set(key,{finding,action,remedy,count:0});
    items.get(key).count++;
  }
  return [...groups.values()].sort((a,b)=>b.date.localeCompare(a.date));
}

export function comparison(row, source, baseline) {
  const info=source.inspections;
  const checked=source.checked_at.slice(0,10);
  if (baseline && (baseline.identity!==identity(row) || !snapshot(row,source).baseline))
    return {warning:'Listing details changed. Confirm the provider and address before relying on saved notes.'};
  if (baseline && (baseline.checked>checked || (info && baseline.edition>info.end)))
    return {warning:'This directory is older than your saved listing.'};
  // On the day of saving, offer the public Alberta comparison immediately.
  // Switch to the saved edition only once the province publishes a newer one.
  const personal=info ? baseline?.edition && baseline.edition<info.end : baseline;
  const before=personal ? baseline.capacity : row.ab_prior;
  const since=personal ? (info ? baseline.edition : baseline.checked) : info?.baseline;
  const through=info?.end || checked;
  const comparable=capacity(before) && capacity(row.capacity);
  const change=comparable && before!==row.capacity;
  const findingDates=info ? timeline(row.ab_history).filter(item=>item.hasFinding && item.date>since) : [];
  return {before,change,comparable,through,since,personal:!!personal,findingDates};
}

function capacityText(row, result) {
  if (!capacity(row.capacity)) return 'Capacity unavailable';
  if (!result.comparable) return row.capacity+' licensed places · No comparable earlier capacity';
  if (!result.change) return row.capacity+' licensed places in both records';
  return 'Licensed places changed from '+result.before+' to '+row.capacity;
}

export function inspectionPanel(row, source, link, baseline) {
  const info=source.inspections, groups=timeline(row.ab_history);
  const panel=el('details','','inspection-panel private');
  const title=groups.length ? 'Inspection history · '+dates(groups.length) : 'No inspection dates listed';
  const summary=el('summary',title);
  if (groups.length) summary.append(el('span','Latest date · '+day(groups[0].date)));
  panel.append(summary);
  const count=groups.filter(group=>group.hasFinding).length;
  panel.append(el('p','Alberta records · '+day(info.start)+' – '+day(info.end)),
    el('p',groups.length ? dates(count)+' with a listed finding of non-compliance. A complaint investigation alone does not establish a finding.' : 'Alberta supplied no dated inspection for this listing. Check directly with the province.'));
  if (/home.based/i.test(row.type)) panel.append(el('p','This history may cover the agency and multiple homes. Ask the agency about the specific home you’re considering.','inspection-note'));
  if (count) panel.append(el('p','Programs can appeal. A remedy date alone cannot confirm resolution. Ask what has changed.'));
  const result=comparison(row,source,baseline);
  panel.append(el('p',result.warning || capacityText(row,result)+' · '+day(result.since)+' to '+day(result.through)+'. Call about openings.','inspection-note'));
  const refs=el('p','','history-links');
  refs.append(link('Alberta child care lookup','https://www.alberta.ca/find-childcare'),
    link('Provincial records','https://open.alberta.ca/opendata/childcareinformation'));
  panel.append(refs);
  for (const group of groups) {
    const item=el('div','','inspection-date');
    item.append(el('strong',day(group.date)));
    for (const [reason,findings] of group.reasons) {
      item.append(el('p','Reason · '+reason,'reason'));
      if (!findings.size) item.append(el('p','No finding listed for this reason.'));
      for (const {finding,action,remedy,count} of findings.values()) {
        const detail=el('div','','inspection-finding');
        detail.append(el('strong','Finding'),el('p',finding));
        if (action) detail.append(el('p','Action · '+action));
        if (remedy) detail.append(el('p','Remedy date · '+day(remedy)+(remedy>info.end?' (after this edition)':'')));
        if (count>1) detail.append(el('p','Same wording on '+count+' source rows.'));
        item.append(detail);
      }
    }
    panel.append(item);
  }
  return panel;
}

export function renderChanges(target, rows, sources, saved, label) {
  target.hidden=true;
  target.replaceChildren();
  const list=el('div','','changes-list');
  let hasAlberta=false;
  for (const row of rows) {
    const source=sources.find(s=>s.id===row.source);
    const base=saved[row.id].baseline;
    if (!row.ab_history && !base) continue;
    hasAlberta ||= !!row.ab_history;
    const result=comparison(row,source,base);
    const cell=el('article');
    cell.append(el('h4',label(row.name)));
    if (result.warning) cell.append(el('p',result.warning));
    else {
      const {since,through,personal,findingDates}=result;
      const period=since===through ? 'Saved on the current directory check' :
        (personal?'Saved listing':'Provincial editions')+' · '+day(since)+' → '+day(through);
      cell.append(el('p',period));
      cell.append(el('p',since===through ? row.capacity+' licensed places' : capacityText(row,result), result.change?'changed':''));
      if (row.ab_history) {
        const days=timeline(row.ab_history).filter(item=>item.date>since);
        const text=findingDates.length ? dates(findingDates.length)+' with findings · Latest '+day(findingDates[0].date)
          : days.length ? 'No finding listed across '+dates(days.length) : 'No inspection dates listed in this interval';
        cell.append(el('p',text,findingDates.length?'changed':''));
        if (since<source.inspections.start) cell.append(el('p','Available history begins '+day(source.inspections.start)+'.'));
      }
    }
    cell.append(el('p',row.province+' · Last source check '+day(source.checked_at.slice(0,10))+
      (source.check_status==='retained'?' · Latest attempt failed':'')));
    const jump=el('button',row.ab_history?'Review inspection history':'Review listing','quiet');
    jump.type='button';
    jump.setAttribute('aria-label',jump.textContent+' · '+label(row.name));
    jump.addEventListener('click',()=>{
      const entry=document.getElementById('sheet-'+row.id);
      const panel=entry.querySelector('.inspection-panel');
      if (panel) panel.open=true;
      (panel?.querySelector('summary') || entry).focus();
      (panel || entry).scrollIntoView({block:'start'});
    });
    cell.append(jump);
    list.append(cell);
  }
  if (!list.childElementCount) return;
  target.hidden=false;
  target.append(el('h3','What changed on my shortlist?'),
    el('p','Licensed places describe capacity. Call to check openings. Saved comparisons stay on this device.'));
  if (hasAlberta) target.append(el('p','Alberta counts dates with findings after the first date shown. When a newer edition arrives, comparisons start from the edition you saved.'));
  target.append(list);
}

// Old personal directory downloads contain neither metadata nor timelines.
export function validateHistories(data, validDay) {
  const source=data.sources.find(s=>s.id==='ab');
  const info=source?.inspections;
  const fail=()=>{throw Error('Alberta inspection records and directory totals do not agree.');};
  if (info && (!source.checked_at || !validDay(info.start) || !validDay(info.end) || !validDay(info.baseline) ||
    info.end!==source.coverage_date || info.start>info.end || info.baseline>=info.end)) fail();
  let rows=0, undated=0, dates=0, findings=0, matched=0, changed=0;
  for (const row of data.facilities) {
    if (!info || row.source!=='ab') {
      if ('ab_history' in row || 'ab_prior' in row) fail();
      continue;
    }
    if (!Array.isArray(row.ab_history) || !row.ab_history.length || !/^ab-[a-f0-9]{32}$/.test(row.id) ||
        !(capacity(row.ab_prior) || row.ab_prior===null) || !(capacity(row.capacity) || row.capacity===null)) fail();
    if (row.ab_prior!==null) {
      matched++;
      if (row.capacity!==null && row.capacity!==row.ab_prior) changed++;
    }
    const seen=new Set();
    for (const item of row.ab_history) {
      rows++;
      if (!Array.isArray(item) || item.length!==5 || item.some(v=>typeof v!=='string')) fail();
      const [date,reason,finding,action,remedy]=item;
      if (!date) {
        if (item.some(Boolean)) fail();
        undated++;
        continue;
      }
      if (!validDay(date) || !reason || date<info.start || date>info.end ||
        (remedy && (!validDay(remedy) || remedy<date)) || (!finding && (action || remedy))) fail();
      seen.add(date);
      if (finding) findings++;
    }
    dates+=seen.size;
  }
  if (info && (source.source_rows!==rows || info.program_dates!==dates || info.undated_rows!==undated ||
    info.finding_rows!==findings || info.comparable!==matched || info.capacity_changes!==changed)) fail();
}

// A moved finding can preserve all totals. Mirror the publisher's row digest
// on imported files to catch accidental damage, without uploading the file.
export async function verifyHistoryDigest(data) {
  const info=data.sources.find(s=>s.id==='ab')?.inspections;
  if (!info) return;
  if (!globalThis.crypto?.subtle) throw Error('Open Care Compass over HTTPS to verify this directory.');
  const entries=data.facilities.filter(r=>r.source==='ab')
    .map(r=>[r.id,r.name,r.address,r.capacity,r.ab_prior,r.ab_history])
    .sort((a,b)=>a[0]<b[0]?-1:1);
  const bytes=new TextEncoder().encode(JSON.stringify(entries));
  const digest=await crypto.subtle.digest('SHA-256',bytes);
  const hex=Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,'0')).join('');
  if (hex!==info.sha256) throw Error('Alberta inspection records have changed inside this file.');
}
