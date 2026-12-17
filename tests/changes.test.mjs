import test from 'node:test';
import assert from 'node:assert/strict';
import {timeline,comparison,snapshot,validateHistories} from '../web/changes.mjs';
import {loadSaved,validDay} from '../web/model.mjs';

const finding=['2026-04-07','COMPLAINT','Published wording','ORDER','2026-10-20'];
const history=[finding,finding,['2026-04-07','INSPECTION','','',''],['2025-12-31','VISIT','Prior','','']];
const row={id:'ab-'+'a'.repeat(32),name:'Sample',source:'ab',address:'One Street',capacity:85,ab_prior:70,ab_history:history};
const source={id:'ab',checked_at:'2026-12-05',coverage_date:'2026-09-30',source_rows:4,
  inspections:{start:'2025-04-01',end:'2026-09-30',baseline:'2025-12-31',
    program_dates:2,undated_rows:0,finding_rows:3,comparable:1,capacity_changes:1}};

test('One program date may have multiple reasons and repeated source rows',()=>{
  const groups=timeline(history);
  assert.equal(groups.length,2);
  assert.equal(groups[0].reasons.size,2);
  assert.equal(groups[0].reasons.get('INSPECTION').size,0);
  assert.deepEqual([...groups[0].reasons.get('COMPLAINT').values()],
    [{finding:'Published wording',action:'ORDER',remedy:'2026-10-20',count:2}]);
  assert.deepEqual(timeline([['','','','','']]),[]);
});

test('Only findings after the first edition qualify, regardless of the remedy date',()=>{
  const result=comparison(row,source);
  assert.equal(result.findingDates.length,1);
  assert.equal(result.change,true);
  assert.equal(result.before,70);
  assert.equal(comparison({...row,ab_prior:null},source).change,false);
  assert.equal(comparison({...row,capacity:null},source).comparable,false);
});

test('Saved details survive storage, use newer editions and refuse comparisons after a move',()=>{
  const entry=snapshot(row,source);
  const saved=loadSaved({getItem:()=>JSON.stringify({[row.id]:entry})});
  const base=saved[row.id].baseline;
  assert.deepEqual(base,entry.baseline);
  assert.equal(comparison(row,source,base).since,'2025-12-31');
  const newer={...source,checked_at:'2027-02-01',inspections:{...source.inspections,end:'2026-12-31'}};
  const result=comparison({...row,capacity:90},newer,base);
  assert.equal(result.before,85);
  assert.equal(result.since,'2026-09-30');
  assert.equal(result.findingDates.length,0);
  assert.match(comparison({...row,address:'Other'},newer,base).warning,/changed/);
  assert.match(comparison(row,source,{...base,checked:'2027-01-01'}).warning,/older/);
  assert.deepEqual(snapshot({...row,location_withheld:true},source),{});
  assert.deepEqual(snapshot({...row,source:'qc',source_rows:2},source),{});
});

test('A local directory may predate inspections, but its history cannot be partial',()=>{
  const validate=(s,r)=>validateHistories({sources:[s],facilities:[r]},validDay);
  validate(source,row);
  validate({id:'ab'},{source:'ab'});
  assert.throws(()=>validate({id:'ab'},row));
  assert.throws(()=>validate(source,{...row,ab_history:history.slice(1)}));
  assert.throws(()=>validate(source,{...row,ab_history:[['2026-02-30',...finding.slice(1)],...history.slice(1)]}));
  assert.throws(()=>validate(source,{...row,ab_prior:85}));
});

test('An imported capture must preserve program-to-history assignments', async()=>{
  const {readFileSync}=await import('node:fs');
  const {verifyHistoryDigest}=await import('../web/changes.mjs');
  const data=JSON.parse(readFileSync(new URL('../web/data/latest.json',import.meta.url)));
  await verifyHistoryDigest(data);
  const a=data.facilities.find(r=>r.ab_history);
  const b=data.facilities.find(r=>r.ab_history && JSON.stringify(r.ab_history)!==JSON.stringify(a.ab_history));
  [a.ab_history,b.ab_history]=[b.ab_history,a.ab_history];
  await assert.rejects(verifyHistoryDigest(data),/changed inside/);
});
