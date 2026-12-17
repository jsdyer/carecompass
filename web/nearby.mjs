// Both downloads are identical for every centre. Never request a location or a provider.
const BOARD='/transitreceipt/data/world/translink/index.json';
const FAIL='The bus timetable and stop map could not be verified together. Please try later.';
const METRES=6371000;
const el=(tag,text,style)=>{
  const node=document.createElement(tag);
  if (text) node.textContent=text;
  if (style) node.className=style;
  return node;
};
const require=value=>{if(!value)throw Error(FAIL);};

export function canFindStops(row){
  const [lon,lat]=row.coordinates || [];
  return row.source==='bc' && row.type==='Licensed Group' && !row.location_withheld && !!row.address?.trim() &&
    Number.isFinite(lat) && Number.isFinite(lon) && lat>48.8 && lat<49.6 && lon> -123.6 && lon< -122.3;
}

export function distance([lon,lat],[x,y]){
  const r=Math.PI/180;
  const a=Math.sin((y-lat)*r/2)**2+Math.cos(lat*r)*Math.cos(y*r)*Math.sin((x-lon)*r/2)**2;
  return 2*METRES*Math.asin(Math.min(1,Math.sqrt(a)));
}

export async function checkedStops(doc,board,now=new Date()){
  const fields=['source','version','sha256','through','checked','count','stops'];
  const bytes=new TextEncoder().encode(JSON.stringify(fields.map(k=>doc[k])));
  const sha=await crypto.subtle.digest('SHA-256',bytes);
  require(Array.from(new Uint8Array(sha),n=>n.toString(16).padStart(2,'0')).join('')===doc.digest);
  require(doc.source===board.source && doc.source_notice===board.source_notice &&
    doc.sha256===board.sha256 && doc.version===board.version &&
    ['America/Vancouver','Etc/GMT+7'].includes(board.timezone) &&
    doc.count===doc.stops.length && doc.count===Object.keys(board.stops).length);
  const today=new Intl.DateTimeFormat('en-CA',{year:'numeric',month:'2-digit',day:'2-digit',timeZone:board.timezone})
    .formatToParts(now).filter(p=>p.type!=='literal');
  const parts=Object.fromEntries(today.map(p=>[p.type,p.value]));
  const stamp=[parts.year,parts.month,parts.day].join('-');
  require(board.days.includes(stamp) && stamp<=doc.through);
  const codes=new Set(), ids=new Set();
  return doc.stops.map(([key,code,name,lat,lon])=>{
    const [id,title,routes]=board.stops[key] || [];
    require(code===id && name===title && !codes.has(code) && !ids.has(key) &&
      /^\d{5}$/.test(code) && Array.isArray(routes) && routes.length &&
      routes.every(line=>/^[A-Z0-9]+$/.test(line) && Object.hasOwn(board.routes,line)));
    codes.add(code); ids.add(key);
    return {code,name,routes,point:[lon/1e6,lat/1e6]};
  });
}

export function closest(point,stops,maxDistance=600){
  return stops.map(stop=>({...stop,metres:distance(point,stop.point)}))
    .filter(stop=>stop.metres<=maxDistance)
    .sort((a,b)=>a.metres-b.metres || a.code.localeCompare(b.code)).slice(0,3);
}

export function boardLink(stop,line){
  if(!stop.routes.includes(line)) throw Error(FAIL);
  return '/transitreceipt/?'+new URLSearchParams({agency:'translink',line,stop:stop.code});
}

let pending;
async function read(url){
  const result=await fetch(url,{credentials:'omit',referrerPolicy:'no-referrer',cache:'no-cache'});
  if(!result.ok)throw Error(FAIL);
  return result.json();
}
async function load(){
  const [doc,board]=await Promise.all([read('./data/boarding-stops.json'),read(BOARD)]);
  return {doc,board,stops:await checkedStops(doc,board)};
}

export function busPanel(row){
  const section=el('details',null,'nearby private');
  section.append(el('summary','Find nearby bus stops'));
  const body=el('div');
  body.setAttribute('role','status');
  section.append(body);
  section.addEventListener('toggle',async()=>{
    if(!section.open)return;
    body.replaceChildren(el('p','Checking the bus timetable…'));
    try{
      const today=Date.now();
      if(!pending || today-pending.at>5*60*1000)pending={at:today,data:load()};
      const {doc,board,stops}=await pending.data;
      const nearby=closest(row.coordinates,stops);
      body.replaceChildren(el('p',nearby.length ?
        'Straight-line distance from the published map point. Check the walking route, street crossings and direction. Choose a bus to see its timetable.' :
        'No verified boarding stop within 600 m in a straight line. Check other ways to get there.'));
      for(const stop of nearby){
        const item=el('section');
        const distance=stop.metres<25?'Under 25 m':'About '+Math.round(stop.metres/10)*10+' m';
        item.append(el('strong',distance+' · '+stop.name+' · #'+stop.code));
        for(const line of stop.routes){
          const a=el('a','Bus '+line+' →');
          a.href=boardLink(stop,line);
          a.referrerPolicy='no-referrer';
          a.setAttribute('aria-label','Bus '+line+' at stop '+stop.code+' in Transit Receipt');
          item.append(a);
        }
        body.append(item);
      }
      body.append(el('p','Only the bus and stop go to Transit Receipt. Stop map checked '+doc.checked.slice(0,10)+
        ' · Schedule through '+board.days.at(-1)+'.','small'),el('p',doc.source_notice,'legend'));
    } catch{
      pending=null;
      const fallback=el('a','Look up a bus in Transit Receipt →');
      fallback.href='/transitreceipt/?agency=translink';
      fallback.referrerPolicy='no-referrer';
      body.replaceChildren(el('p',FAIL),fallback);
    }
  });
  return section;
}
