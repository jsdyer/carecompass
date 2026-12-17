import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {checkedStops,canFindStops,closest,boardLink,distance} from '../web/nearby.mjs';

const doc=JSON.parse(readFileSync(new URL('../web/data/boarding-stops.json',import.meta.url)));
const board={...doc,timezone:'Etc/GMT+7',days:[doc.through],routes:{99:'Bus'},
  stops:Object.fromEntries(doc.stops.map(([id,code,name])=>[id,[code,name,['99']]]))};
const date=new Date(doc.through+'T15:00:00Z');
const point={source:'bc',type:'Licensed Group',address:'Centre address',coordinates:[-122.6,49.1]};

test('Nearby bus search excludes other area, private, unknown and family locations',()=>{
  assert.equal(canFindStops(point),true);
  for(const diff of [{location_withheld:true},{source:'ab'},{type:'Family'},{address:''},
    {coordinates:null},{coordinates:[-119,49]},{coordinates:[-122.6,Infinity]}])
    assert.equal(canFindStops({...point,...diff}),false);
});

test('Check all boarding points and reject expired, mismatched or relabelled timetable data',async()=>{
  const rows=await checkedStops(doc,board,date);
  assert.equal(rows.length,doc.count);
  assert.equal(rows[0].point[1],doc.stops[0][3]/1e6);
  assert.deepEqual(closest(rows[0].point,rows)[0].metres,0);
  for (const diff of [{source_notice:''},{version:'wrong'},{sha256:'stale'},{routes:{}},{days:[]},
    {stops:{...board.stops,[doc.stops[0][0]]:board.stops[doc.stops[1][0]]}}])
    await assert.rejects(checkedStops(doc,{...board,...diff},date));
  const changed=structuredClone(doc);
  changed.stops[0][3]+=20;
  await assert.rejects(checkedStops(changed,board,date));
  const tomorrow=new Date(+date+86400000);
  await assert.rejects(checkedStops(doc,{...board,days:[tomorrow.toISOString().slice(0,10)]},tomorrow));
});

test('Only three closest within 600 m and a verified bus code and stop go to the timetable',()=>{
  const rows=[.1,.0004,.0003,.0002,.0001].map((delta,i)=>({
    point:[-122.6,49.1+delta],code:'5111'+i,routes:['R1'],name:'Private test',id:'hidden'}));
  assert.ok(Math.abs(distance(point.coordinates,rows[0].point)-11119.5)<1);
  assert.deepEqual(closest(point.coordinates,rows).map(r=>r.code),['51114','51113','51112']);
  assert.deepEqual(closest(point.coordinates,[rows[0]]),[]);
  assert.equal(boardLink(rows[1],'R1'),'/transitreceipt/?agency=translink&line=R1&stop=51111');
  assert.throws(()=>boardLink(rows[1],'9'));
});
