import test from 'node:test';
import assert from 'node:assert/strict';
import {unpack,period,summarize,movement,metric,timeline,matches,followNote} from '../web/alberta-history/model.mjs';

const snapshot=(i,capacity,t=2,findings=0)=>[i,t,capacity,1,findings,0,1,false];
const profile=(key,id,...rows)=>unpack([key,id,'École Test','City',false,false,rows]);
const a=profile('a','123',snapshot(1,10),snapshot(2,20,2,1));
const b=profile('b','234',snapshot(1,20));
const c=profile('c','234',snapshot(2,24,3));
const d=profile('d','345',snapshot(2,null));
const records=[a,b,c,d];
const editions=period([{month:'2020-12'},{month:'2021-03'},{month:'2021-06'},{month:'2021-09',gap:'Unavailable'},{month:'2021-12'}],1);

test('overlap is never added across quarters, missing capacities and gaps stay separate',()=>{
  const series=summarize(records,editions);
  assert.equal(series.length,4);
  assert.equal(series[1].known,2);
  assert.equal(series[1].missing,1);
  assert.equal(metric(series[1],'capacity'),44);
  assert.equal(metric(series[1],'rate'),100/3);
  assert.equal(metric(series[2],'records'),null);
  assert.equal(metric(series[3],'rate'),null);
  assert.equal(movement(records,series,4),null);
  assert.equal(movement(records,series,1),null);
  assert.ok(matches(a,'123 ecole'));
});
test('a new spelling or change of type is not an arrival or departure',()=>{
  const series=summarize(records,editions,'City','2');
  const change=movement(records,series,2);
  assert.deepEqual(change.changed,[a]);
  assert.deepEqual(change.added,[d]);
  assert.deepEqual(change.left,[]);
  assert.equal(series[1].items.length,2);
});
test('latest mention wins even if a record returns to its first version',()=>{
  const original=[1,2,0,0,'','',2], revised=[1,0,0,0,'','',1];
  const [event]=timeline([['2021-01-01',[[[1,3],[original]],[[2],[revised]]]]],['','Visit','Section 1']);
  assert.ok(event.changed && event.revised);
  assert.equal(event.parts[0].rows[0].count,2);
  assert.equal(event.parts[0].rows[0].finding,'Section 1');
});
test('multiplicity is part of a finding, a new action alone is not',()=>{
  const one=[1,2,0,0,'','',1], two=[1,2,0,0,'','',2], action=[1,2,0,3,'','',1];
  const [a,b]=timeline([['2025-08-13',[[[40],[two]],[[41],[one]]]],
    ['2025-08-14',[[[40],[one]],[[41],[action]]]]],['','Visit','Section 1','Order']);
  assert.ok(a.revised);
  assert.ok(b.changed&&!b.revised);
});

test('flag dates before inspection or after only the first overlapping quarter',()=>{
  const months=['2022-06','2022-09'];
  assert.equal(followNote('2022-06-17','2022-08-04',months),' (later than 2022-06)');
  assert.match(followNote('2022-06-17','2022-06-15',months),/before the inspection/);
  assert.equal(followNote('2022-06-17','2022-06-20',months),'');
});
test('literal zero is reported separately and excluded from changes',()=>{
  const p=profile('z','001',snapshot(1,71),snapshot(2,0));
  const series=summarize([p],editions);
  assert.equal(series[1].zero,1);
  assert.equal(series[1].missing,0);
  assert.equal(metric(series[1],'capacity'),0);
  assert.deepEqual(movement([p],series,2).changed,[]);
});

import {overlaps,overlapCSV} from '../web/alberta-history/model.mjs';
import {readFileSync} from 'node:fs';
test('provincial comparison retains every program-date once and skips gaps and regime changes',()=>{
  const manifest=JSON.parse(readFileSync(new URL('../web/alberta-history/data/manifest.json',import.meta.url)));
  const pairs=overlaps(manifest.editions);
  assert.equal(pairs.length,38);
  assert.ok(!pairs.some(p=>['2021-03','2021-12','2026-09'].includes(p.month)));
  assert.deepEqual(pairs.slice(-1).map(p=>[p.month,p.total,p.shared,p.revised,p.after,p.unmatched,p.excluded]),
    [['2025-12',12546,10181,29,2240,120,5]]);
  const csv=overlapCSV(pairs);
  assert.equal(csv.trim().split('\r\n').length,39);
  assert.ok(csv.includes(pairs[0].previousURL) && csv.includes(pairs[0].url));
  assert.ok(!csv.includes('program_id'));
  for (const change of [{shared:0},{revised:90000},{unmatched:-1},{earlier:'2025-03'}]) {
    const changed=structuredClone(manifest.editions);
    Object.assign(changed[41].overlap,change);
    assert.throws(()=>overlaps(changed),/Inconsistent/);
  }
});
