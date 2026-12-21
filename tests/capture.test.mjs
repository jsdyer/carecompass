import test from 'node:test';
import assert from 'node:assert/strict';
import {validateCapture, manitobaNotice} from '../web/model.mjs';
import {readFileSync} from 'node:fs';

test('Manitoba compares matched facility IDs and respects earlier or malformed captures',()=>{
  const data={record_count:1239,finder_comparison:{reported:645,open:644,matched:643}};
  assert.match(manitobaNotice(data), /643 of the 1,239 earlier Manitoba listings/);
  assert.match(manitobaNotice(data), /does not mean the provider closed/);
  const withReplacements = {record_count:10,finder_comparison:{reported:10,open:10,matched:8}};
  assert.match(manitobaNotice(withReplacements), /matches.*unusually short.*8 of the 10 earlier/);
  for (const comparison of [undefined,{reported:645,open:644,matched:645},{reported:645,open:644,matched:'643'}])
    assert.doesNotMatch(manitobaNotice({...data,finder_comparison:comparison}), /of the/);
});
const facility=(source,id)=>({source,id:source+'-'+id,province:source.toUpperCase(),name:'Example',
  ages:{infant:null},operating:{},programs:{},inspection_dates:[]});
function sample(){
  return {schema:1,checked_at:'2026-01-01T00:00:00Z',record_count:2,
    sources:[{id:'bc',record_count:1},{id:'ab',record_count:1}],
    facilities:[facility('bc',1),facility('ab',1)]};
}
test('The full publication and an earlier schema-1 export reconcile',()=>{
  validateCapture(JSON.parse(readFileSync(new URL('../web/data/latest.json',import.meta.url))));
  const old=sample();
  delete old.record_count;
  validateCapture(old);
});
test('Repeated and orphaned identities cannot attach saved details to more than one listing',()=>{
  const data=sample();
  data.facilities[1]=facility('bc',1);
  assert.throws(()=>validateCapture(data),/ID appears/);
  for (const bad of [{id:'ab-1'},{province:'ON'},{source:'on'},{id:'constructor'}]){
    const mismatch=sample();
    Object.assign(mismatch.facilities[0],bad);
    assert.throws(()=>validateCapture(mismatch),/directory source/);
  }
});
test('Preserving the total cannot hide a missing regional list',()=>{
  const data=sample();
  data.facilities[1]=facility('bc',2);
  assert.throws(()=>validateCapture(data),/BC listing count/);
  data.facilities.pop();
  assert.throws(()=>validateCapture(data),/directory total/);
});
test('Reject unsupported captures and invalid later rows before building cards',()=>{
  for (const change of [d=>d.checked_at='2026-02-30',d=>d.sources.push(d.sources[0]),
    d=>d.facilities[1].phone={},d=>d.facilities[1].ages.infant='true',d=>d.sources[1].record_count='1']){
    const data=sample();
    change(data);
    assert.throws(()=>validateCapture(data));
  }
});

test('Equal counts and a complete ID set cannot hide a swap of two unique contacts',()=>{
  const published=sample();
  published.sources=[{id:'bc',record_count:2}];
  published.facilities=[1,2].map(id=>({...facility('bc',id),city:'Langley',address:id+' Main St'}));
  const archive=structuredClone(published);
  archive.facilities.reverse();
  validateCapture(archive,published); // order alone does not matter
  [archive.facilities[0].id,archive.facilities[1].id]=['bc-1','bc-2'];
  assert.throws(()=>validateCapture(archive,published),/mix up saved contacts/);
  archive.facilities[0].address='1 Main St';
  validateCapture(archive,published); // shared premises
  archive.facilities[0].address='15 Main St';
  archive.facilities[1].id='bc-retired';
  validateCapture(archive,published); // renamed/moved provider and retired ID
});

test('Carried Saskatchewan numbers need a matching earlier date, notice and count',()=>{
  const date='2026-12-14T07:42:53Z';
  const s={schema:1,checked_at:'2026-12-17T02:30:00Z',
    sources:[{id:'sk',record_count:1,collection_method:'service_registry',earlier_phone_count:1,
      earlier_phone_checked_at:date}],
    facilities:[{...facility('sk',1),phone:'306-555-0111',phone_checked_at:date,contact_note:'Earlier number'}]};
  validateCapture(s);
  for (const damage of [d=>delete d.facilities[0].contact_note,d=>d.facilities[0].phone_checked_at=d.checked_at,
      d=>d.sources[0].earlier_phone_count=0,d=>d.facilities[0].phone='']) {
    const broken=structuredClone(s);
    damage(broken);
    assert.throws(()=>validateCapture(broken),/Saskatchewan phone/);
  }
});

import {comparisonDetails} from '../web/model.mjs';
test('source reviews show matched earlier groups separately from profile counts',()=>{
  const mb={id:'mb',record_count:5,check_failed_at:'short_inventory',
    finder_groups:[{type:'Centre',saved:4,matched:3},{type:'Home',saved:1,matched:0}],
    finder_comparison:{reported:4,open:4,matched:3}};
  assert.deepEqual(comparisonDetails(mb).rows,['Centre · 3 of 4 matched','Home · 0 of 1 matched']);
  assert.equal(comparisonDetails({...mb,record_count:6}),null);
  assert.equal(comparisonDetails({...mb,finder_comparison:undefined}),null);
  const counts={reported:5,distinct:3,locations:2,location_distinct:4,shared:3,reviewed_at:'2026-12-18T05:00:00Z'};
  const nt={id:'nt',record_count:8,directory_comparison:counts};
  assert.match(comparisonDetails(nt).rows[1],/2 location searches · 4 distinct links/);
  assert.match(comparisonDetails(nt).note,/8 earlier listings/);
  assert.equal(comparisonDetails({...nt,directory_comparison:{...counts,shared:5}}),null);
  assert.equal(comparisonDetails({id:'nt'}),null);
});
