import {unpack,period,summarize,movement,metric,timeline,matches,followNote,overlaps,overlapCSV} from './model.mjs';

const $=id=>document.getElementById(id);
const node=(tag,text='',cls='')=>Object.assign(document.createElement(tag),{textContent:text,className:cls});
const link=(text,href)=>Object.assign(node('a',text),{href});
const num=n=>n===null?'—':n.toLocaleString('en-CA',{maximumFractionDigits:1});
const date=s=>new Date(s+'-01T00:00:00Z').toLocaleString('en-CA',{month:'short',year:'numeric',timeZone:'UTC'});
const typeName=s=>s[0]+s.slice(1).toLowerCase();
const option=(label,value)=>new Option(label,value);
const version=new URL(import.meta.url).search;
async function read(name) {
  const res=await fetch('./data/'+name+'.json'+version);
  if (!res.ok) throw new Error('Archive unavailable');
  return res.json();
}
let meta,profiles,periods,series,current,change,lookup,limit,selection=0;
const dataCache=new Map();
const profile=$('profile');

function sources() {
  $('usage').href=meta.usage;
  $('review').textContent='Reviewed '+meta.reviewed+'. Downloads are the original Alberta files. Each row below describes the entire provincial edition. The files may have changed since review.';
  for (const ed of meta.editions) {
    const li=node('li');
    li.append(ed.url?link(date(ed.month),ed.url):date(ed.month),' · ',ed.gap||
      num(ed.rows)+' rows · '+num(ed.programs)+' IDs · '+num(ed.mixed)+' with uncertain details · '+num(ed.contested)+' disputed capacities');
    if (ed.month==='2017-06') li.append(' · Excel workbook labelled CSV');
    $('files').append(li);
  }
}
function setupPairs() {
  const pairs=overlaps(meta.editions).reverse();
  if (!pairs.length) return;
  const pick=$('pair');
  pick.replaceChildren(...pairs.map(p=>option(date(p.earlier)+' → '+date(p.month),p.month)));
  const selected=new URLSearchParams(location.search).get('pair');
  if (pairs.some(p=>p.month===selected)) pick.value=selected;
  function showPair() {
    const p=pairs[pick.selectedIndex];
    const matched=node('strong',num(p.shared)+' of '+num(p.total));
    $('matched').replaceChildren(matched,' program-dates in '+date(p.month)+' also appear in '+date(p.earlier)+
      (p.total?' ('+num(100*p.shared/p.total)+'%).':'.'));
    const categories=[[p.shared,'Matched in both editions'],[p.after,'Dated after the earlier quarter'],
      [p.unmatched,'Older date without a match'],[p.excluded,'Identity uncertain, set aside']];
    $('parts').replaceChildren(...categories.map(([n,label])=>{
      const li=node('li'),track=node('div'),bar=node('span');
      bar.style.width=(p.total?100*n/p.total:0)+'%';
      track.append(bar);
      li.append(node('span',label),node('b',num(n)),track);
      return li;
    }));
    $('revisions').textContent='Of the '+num(p.shared)+' shared program-dates, '+num(p.revised)+
      ' had a change in the text or number of recorded findings. These are included in the matched count.';
    $('pair-sources').replaceChildren('Alberta files · ',link(date(p.earlier),p.previousURL),' · ',link(date(p.month),p.url),
      ' · ',link('Link to this comparison','?pair='+p.month+'#overlap'));
  }
  pick.onchange=showPair;
  $('save-overlaps').onclick=()=>{
    const blob=new Blob([overlapCSV(pairs)],{type:'text/csv;charset=utf-8'});
    const a=link('',URL.createObjectURL(blob));
    a.download='alberta-quarterly-overlap.csv';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  };
  showPair();
  $('overlap').hidden=false;
}
function closeProfile() {
  selection++;
  profile.hidden=true;
  profile.replaceChildren();
  if (location.hash.startsWith('#listing=')) history.replaceState(null,'',location.pathname+location.search);
}
async function openPeriod(key='') {
  closeProfile();
  $('workspace').hidden=true;
  $('load').hidden=false;
  $('load').textContent='Opening the provincial archive…';
  try {
    const era=Number($('era').value);
    if (!dataCache.has(era)) dataCache.set(era,(await read('list-'+era)).map(unpack).sort((a,b)=>a.name.localeCompare(b.name)));
    profiles=dataCache.get(era);
    lookup=new Map(profiles.map(p=>[p.key,p]));
    periods=period(meta.editions,era);
    const cities=new Set(), types=new Set();
    for (const p of profiles) {
      if (p.city) cities.add(p.city);
      for (const s of p.snapshots.values()) types.add(s.type);
    }
    $('city').replaceChildren(option('All Alberta',''),...[...cities].sort().map(v=>option(v,v)));
    $('type').replaceChildren(option('All published types',''),...[...types].sort((a,b)=>meta.types[a].localeCompare(meta.types[b]))
      .map(k=>option(typeName(meta.types[k]),k)));
    $('month').replaceChildren(...periods.filter(e=>!e.gap).reverse().map(e=>option(date(e.month),e.i)));
    $('query').value='';
    const requested=lookup.get(key);
    const params=new URLSearchParams(location.search);
    const city=(params.get('city')||'').toUpperCase();
    if (cities.has(city)) $('city').value=city;
    const edition=periods.find(e=>!e.gap&&e.month===params.get('month'));
    if (edition) $('month').value=edition.i;
    if (requested) {
      $('month').value=[...requested.snapshots.keys()].at(-1);
      $('city').value=requested.city;
    }
    $('caveat').textContent=era?
      'Licensing changed in February 2021. Early releases include older inspections. September 2026 uses new type labels. A missing label can leave a quarter empty.':
      'Before February 2021, different programs at a single location could have separate licences. These totals cannot be compared directly with the later period.';
    $('load').hidden=true;
    $('workspace').hidden=false;
    refresh();
    if (requested) showProfile(requested);
    else if (key) {
      $('load').hidden=false;
      $('load').textContent='That listing could not be matched. Search by name or source ID below.';
    } else if (location.hash) $(location.hash.slice(1))?.scrollIntoView();
  } catch (error) {
    console.error(error);
    $('load').hidden=false;
    $('load').textContent='Could not open this edition. Reload the page or use the provincial catalogues below.';
  }
}

function refresh() {
  series=summarize(profiles,periods,$('city').value,$('type').value);
  const tbody=$('totals');
  tbody.replaceChildren();
  for (const s of [...series].reverse()) {
    const tr=node('tr');
    tr.append(node('th',date(s.month)));
    if (s.gap) tr.append(Object.assign(node('td',s.gap),{colSpan:8}));
    else {
      for (const v of [s.items.length,s.known?s.spaces:null,s.missing,s.withDates,s.withFinding,s.dates,s.marked]) tr.append(node('td',num(v)));
      const file=node('td');
      file.append(link('File ↗',s.url));
      tr.append(file);
    }
    tbody.append(tr);
  }
  choose();
}
function choose() {
  closeProfile();
  current=series.find(s=>s.i===Number($('month').value));
  change=movement(profiles,series,current.i);
  const s=current;
  draw();
  const facts=[
    [num(s.items.length),'listed IDs'],
    [num(s.known?s.spaces:null),'licensed places reported'],
    [num(s.withDates),'IDs with a dated inspection'],
    [num(s.withFinding),'IDs with a recorded finding']
  ];
  $('stats').replaceChildren(...facts.map(([value,title])=>{
    const block=node('div');
    block.append(node('strong',value),title);
    return block;
  }));
  $('limits').textContent=date(s.month)+' · '+num(s.marked)+' of '+num(s.dates)+' program-dates had a finding. '+
    num(s.zero)+' IDs report zero places. '+num(s.missing)+' IDs lack a usable capacity ('+num(s.conflicts)+' conflicting). '+num(s.ambiguous)+' have uncertain listing details. '+
    num(s.blank)+' undated rows excluded from inspection counts. No finding listed does not establish a clean inspection.';
  if (s.zero) $('limits').append(' A reported zero can reflect a reporting change. We keep it in the table and exclude it from comparable capacity changes. It cannot confirm a loss of places.');
  const opts=[option('All editions in this period','all'),option('In '+date(s.month),'now')];
  if (change) {
    const {before,added,left,changed}=change;
    $('compare').textContent='Compared with '+date(before.month)+' · '+num(added.length)+' IDs newly listed, '+num(left.length)+
      ' no longer listed and '+num(changed.length)+' comparable listings with changed capacity. These are changes in the files. They do not confirm openings or closures.';
    opts.push(option('Newly listed IDs','added'),option('No longer listed IDs','left'),option('Capacity changed','changed'));
  } else $('compare').textContent='No adjacent earlier release in this period. Changes across missing quarters are unknown.';
  $('subset').replaceChildren(...opts);
  results();
}
function draw() {
  const kind=$('metric').value;
  const max=Math.max(1,...series.map(s=>metric(s,kind)??0));
  const formatted=s=>metric(s,kind)===null?'No value':num(metric(s,kind))+(kind==='rate'?'%':'');
  const bars=$('bars');
  bars.replaceChildren();
  for (const s of series) {
    const b=node('button'), stripe=node('span');
    b.type='button';
    b.title=date(s.month)+' · '+(s.gap||formatted(s));
    b.setAttribute('aria-label',b.title);
    b.setAttribute('aria-pressed',String(current===s));
    b.disabled=!!s.gap;
    const v=metric(s,kind);
    if (v===null) stripe.className='gap';
    else stripe.style.height=Math.max(2,100*v/max)+'%';
    b.append(stripe);
    b.onclick=()=>{ $('month').value=s.i; choose(); bars.children[series.indexOf(s)].focus({preventScroll:true}); };
    bars.append(b);
  }
  $('axis').replaceChildren(...[series[0],series[Math.floor(series.length/2)],series.at(-1)].map(s=>node('span',date(s.month))));
  const gaps=series.filter(s=>s.gap).map(s=>date(s.month));
  $('legend').textContent=date(current.month)+' · '+$('metric').selectedOptions[0].text+' · '+formatted(current)+
    '. Choose a bar to inspect a quarter. Stripes mark missing values.'+(gaps.length?' Missing editions · '+gaps.join(', ')+'.':'');
}
function results(more=false) {
  limit=more?limit+12:6;
  const scope=$('subset').value;
  const pool=scope==='all'?[...new Set(series.flatMap(s=>s.items))].sort((a,b)=>a.name.localeCompare(b.name)):
    scope==='now'?current.items:change[scope];
  const filtered=pool.filter(p=>matches(p,$('query').value));
  $('count').textContent=num(filtered.length)+' matching histories · '+num(Math.min(filtered.length,limit))+' shown. A change in name or address can split one ID into separate histories.';
  $('results').replaceChildren();
  for (const p of filtered.slice(0,limit)) {
    const b=node('button');
    b.type='button';
    const dates=[...p.snapshots.keys()].map(i=>date(meta.editions[i].month));
    const time=dates.length===1?dates[0]:dates[0]+' – '+dates.at(-1);
    const note=scope==='changed'?p.snapshots.get(change.before.i).places+' → '+p.snapshots.get(current.i).places+' places':time;
    b.append(node('strong',p.name),node('span',(p.city||'Unclear city')+' · '+note),node('small','ID …'+p.id.slice(-8)+' · '+dates.length+' editions'));
    b.onclick=()=>showProfile(p);
    $('results').append(b);
  }
  $('more').hidden=filtered.length<=limit;
}
function table(p) {
  const scroll=node('div','','scroll'),t=node('table'),head=node('tr');
  scroll.tabIndex=0;
  scroll.setAttribute('role','region');
  scroll.setAttribute('aria-label','Licensed capacity and inspection counts by edition');
  for (const h of ['Edition','Published type','Places','Dates','With finding','Undated rows','Source']) head.append(node('th',h));
  t.append(head);
  for (const s of [...periods].reverse()) {
    const row=p.snapshots.get(s.i),tr=node('tr');
    tr.append(node('th',date(s.month)));
    if (!row) tr.append(Object.assign(node('td',s.gap||'No matching listing'),{colSpan:6}));
    else {
      tr.className='observed';
      for (const v of [typeName(meta.types[row.type]),row.conflict?'Conflicting':num(row.places),row.dated,row.findings,row.undated]) tr.append(node('td',v));
      const td=node('td');
      td.append(link('File ↗',s.url));
      tr.append(td);
    }
    t.append(tr);
  }
  scroll.append(t);
  return scroll;
}
function historyEntry(entry) {
  const details=node('details');
  const main=entry.parts[0];
  const label=main.rows.some(r=>r.finding)?'Finding listed':'No finding listed';
  const summary=node('summary',entry.day+' · '+label);
  if (entry.changed) summary.append(node('span',entry.revised?'Finding text or count changed':'Record changed','badge'));
  details.append(summary);
  if (entry.day<'2021-02' && $('era').value==='1') details.append(node('p','This date precedes the change in licensing.'));
  for (const version of entry.parts) {
    const months=version.editions.map(i=>meta.editions[i].month);
    const box=node('div','','version');
    box.append(node('strong',version===main?'Latest record for this date':'Earlier version'));
    const sources=node('p','','hint');
    sources.append('Appears in ');
    for (const [j,i] of version.editions.entries()) {
      const ed=meta.editions[i];
      if (j) sources.append(' · ');
      sources.append(link(date(ed.month),ed.url));
    }
    box.append(sources);
    for (const row of version.rows) {
      const item=node('div','','finding');
      item.append(node('strong',row.reason||'No reason supplied'),node('p',row.finding||'No non-compliance listed for this row.'));
      for (const [key,value] of [['Schedule',row.schedule],['Action',row.action],['Remedy date',row.remedy],['Review date',row.review]]) {
        if (value) item.append(node('p',key+' · '+value+(key.endsWith('date')?followNote(entry.day,value,months):'')));
      }
      if (row.count>1) item.append(node('small',row.count+' identical source rows per edition'));
      box.append(item);
    }
    details.append(box);
  }
  return details;
}
async function showProfile(p) {
  const request=++selection;
  const era=$('era').value;
  history.replaceState(null,'','?period='+era+'#listing='+p.key);
  const back=link('↑ Find another listing','#directory');
  back.onclick=()=>{closeProfile();};
  profile.replaceChildren(back,node('h2',p.name),node('p',(p.city||'City unclear')+' · ID '+p.id,'hint'));
  const snapshots=[...p.snapshots.values()];
  const caps=snapshots.map(r=>r.places).filter(n=>n>0);
  const range=caps.length?num(Math.min(...caps))+(Math.min(...caps)!==Math.max(...caps)?' to '+num(Math.max(...caps)):'')+' licensed places in positive reports':'No comparable capacity';
  profile.append(node('p',snapshots.length+' matching editions · '+range+'. Missing matches cannot establish closures.'));
  const editions=node('details');
  editions.append(node('summary','Licensed places by edition'),node('p','Includes all matching types in this period.'));
  if (snapshots.some(r=>r.places===0)) profile.append(node('p','A source lists zero capacity. We show the zero in the table but omit it from the range. Confirm any change with Alberta.'));
  editions.append(table(p));
  profile.append(editions);
  profile.hidden=false;
  profile.focus({preventScroll:true});
  profile.scrollIntoView({block:'start'});
  if (p.mixed) {
    profile.append(node('p','Details in this edition disagree or are incomplete. Individual inspection details are withheld because we cannot confidently associate them with a single listing.'));
    return;
  }
  if (p.isolated) profile.append(node('p','This edition uses a placeholder ID. We keep it separate from every other edition.'));
  const status=node('p','Opening the inspection history…');
  profile.append(node('h3','Inspection timeline'),status);
  try {
    const block=snapshots.some(r=>r.dated)?await read('dates-'+p.key.slice(0,2)):{};
    if (request!==selection) return;
    if (!block[p.key]&&snapshots.some(r=>r.dated)) throw new Error('Incomplete timeline');
    const entries=timeline(block[p.key]||[],meta.labels);
    const changed=entries.filter(e=>e.changed);
    status.textContent=num(entries.length)+' distinct dates · '+num(changed.length)+' with revised entries. Expand a date to compare editions.';
    if (!entries.length) { status.append(' No dated entries were supplied for this history.'); return; }
    profile.append(node('p','A complaint investigation alone does not establish a finding. A remedy date cannot confirm current status. Home agency records may cover several providers.','hint'));
    const note=node('details');
    note.append(node('summary','How dates are counted'),node('p','Each date appears once, with the latest entry as its heading. A date missing from a later file may have aged out of its window.'));
    profile.append(note);
    const list=node('div','','days');
    if (changed.length) {
      const toggle=node('input');
      toggle.type='checkbox';
      const label=node('label','', 'toggle');
      label.append(toggle,' Only dates with revised entries');
      toggle.onchange=()=>list.replaceChildren(...(toggle.checked?changed:entries).map(historyEntry));
      profile.append(label);
    }
    list.append(...entries.map(historyEntry));
    profile.append(list);
  } catch {
    if (request===selection) status.textContent='Could not load the dates. Select the listing again or check its original files.';
  }
}

$('era').onchange=()=>{history.replaceState(null,'','?period='+$('era').value);openPeriod();};
for (const id of ['city','type']) $(id).onchange=refresh;
$('month').onchange=choose;
$('metric').onchange=draw;
$('more').onclick=()=>results(true);
$('query').oninput=()=>{closeProfile(); results();};
$('subset').onchange=()=>{closeProfile(); results();};
try {
  meta=await read('manifest');
  sources();
  setupPairs();
  const params=new URLSearchParams(location.search);
  $('era').value=params.get('period')==='0'?'0':'1';
  await openPeriod(location.hash.match(/^#listing=([0-9a-f]{16})$/)?.[1]);
} catch (error) {
  $('load').textContent='The archive did not load. Reload or use the provincial catalogues below.';
}

// A second shared link may change only the fragment of an already open archive.
window.addEventListener('hashchange',()=>{
  if (!location.hash.startsWith('#listing=') || !meta) return;
  const key=location.hash.match(/^#listing=([a-f0-9]{16})$/)?.[1];
  if (key) openPeriod(key);
});
