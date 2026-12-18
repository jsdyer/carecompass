// Array layouts are intentionally compact. Decode here so all filters use named fields.
export function unpack([key,id,name,city,isolated,mixed,rows]) {
  const snapshots=new Map(rows.map(([i,type,places,dated,findings,undated,rows,conflict])=>
    [i,{type,places,dated,findings,undated,rows,conflict}]));
  return {key,id,name,city,isolated,mixed,snapshots};
}
export function period(editions,era) {
  return editions.flatMap((ed,i)=>Number(ed.month>='2021')===era ? [{...ed,i}] : []);
}
export function summarize(profiles,editions,city='',type='') {
  const series=editions.map(ed=>({...ed,items:[],known:0,zero:0,spaces:0,dates:0,marked:0,
    missing:0,withDates:0,withFinding:0,ambiguous:0,conflicts:0,blank:0}));
  const byIndex=new Map(series.map(v=>[v.i,v]));
  for (const p of profiles) {
    if (city && city!==p.city) continue;
    for (const [i,row] of p.snapshots) {
      if (type!=='' && row.type!==Number(type)) continue;
      const s=byIndex.get(i);
      if (!s || s.gap) continue;
      s.items.push(p);
      if (row.places===null) s.missing++;
      else { s.spaces+=row.places; s.known++; if (!row.places) s.zero++; }
      s.withDates+=Number(row.dated>0);
      s.withFinding+=Number(row.findings>0);
      s.ambiguous+=Number(p.mixed);
      s.conflicts+=Number(row.conflict);
      s.dates+=row.dated;
      s.marked+=row.findings;
      s.blank+=row.undated;
    }
  }
  return series;
}
// Compare adjacent complete editions only. Filter on the side being counted.
// A name, address or category change must never masquerade as an arrival/departure.
export function movement(profiles,series,selected) {
  const n=series.findIndex(s=>s.i===selected);
  const now=series[n], before=series[n-1];
  if (!now || !before || now.gap || before.gap) return null;
  const ids=i=>new Set(profiles.filter(p=>p.snapshots.has(i)).map(p=>p.id));
  const earlier=ids(before.i), later=ids(now.i);
  const added=now.items.filter(p=>!p.isolated&&!earlier.has(p.id));
  const left=before.items.filter(p=>!p.isolated&&!later.has(p.id));
  const changed=now.items.filter(p=>{
    const a=p.snapshots.get(before.i), b=p.snapshots.get(now.i);
    return a && a.type===b.type && a.places>0 && b.places>0 && a.places!==b.places;
  });
  return {added,left,changed,before};
}
export function metric(s,kind) {
  if (s.gap) return null;
  if (kind==='capacity') return s.known?s.spaces:null;
  if (kind==='records') return s.items.length;
  if (kind==='count') return s.withFinding;
  return s.withDates?100*s.withFinding/s.withDates:null;
}
export function timeline(dates,labels) {
  return dates.map(([day,versions])=>{
    const parts=versions.map(([editions,rows])=>({editions,rows:rows.map(([a,b,c,d,remedy,review,count])=>
      ({reason:labels[a],finding:labels[b],schedule:labels[c],action:labels[d],remedy,review,count}))}));
    parts.sort((a,b)=>b.editions.at(-1)-a.editions.at(-1));
    const findings=parts.map(v=>JSON.stringify(v.rows.flatMap(r=>r.finding?Array(r.count).fill(r.finding):[]).sort()));
    return {day,parts,changed:parts.length>1,revised:new Set(findings).size>1};
  });
}
export const fold=s=>s.normalize('NFD').replace(/\p{M}/gu,'').toLowerCase().trim();
export function matches(p,query) {
  const text=fold(p.name+' '+p.city+' '+p.id);
  return fold(query).split(/\s+/).every(t=>text.includes(t));
}

export function followNote(day,value,months) {
  if (value<day) return ' (before the inspection in the source, check with Alberta)';
  const earlier=months.filter(m=>m<value.slice(0,7));
  return earlier.length?' (later than '+earlier.join(', ')+')':'';
}

// These figures describe the whole province. Do not estimate local overlap by
// applying provincial rates to the currently filtered set of programs.
export function overlaps(editions) {
  return editions.flatMap((ed,i)=>{
    const before=editions[i-1];
    const comparable=before && !ed.gap && !before.gap && (ed.month<'2021')===(before.month<'2021');
    const p=ed.overlap;
    if (!comparable && !p) return [];
    if (!comparable || !p || p.earlier!==before.month ||
        (Number(ed.month.slice(0,4))-Number(before.month.slice(0,4)))*12+
          Number(ed.month.slice(5))-Number(before.month.slice(5))!==3 ||
        ![ed.dated,before.dated,p.shared,p.after,p.unmatched,p.excluded,p.revised].every(v=>Number.isSafeInteger(v)&&v>=0) ||
        p.shared>before.dated || p.revised>p.shared || p.shared+p.after+p.unmatched+p.excluded!==ed.dated)
      throw new Error('Inconsistent Alberta comparison');
    return [{...p,month:ed.month,total:ed.dated,previousURL:before.url,url:ed.url}];
  });
}

export function overlapCSV(pairs) {
  const columns=['earlier','month','total','shared','after','unmatched','excluded','revised','previousURL','url'];
  const headings=['earlier_edition','later_edition','later_program_dates','matched_both','dated_after_prior_quarter',
    'older_without_match','uncertain_identity','changed_findings_among_matched','earlier_source','later_source'];
  return [headings,...pairs.map(p=>columns.map(k=>p[k]))].map(row=>
    row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(',')).join('\r\n')+'\r\n';
}
