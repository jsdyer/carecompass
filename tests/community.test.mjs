import test from 'node:test';
import assert from 'node:assert/strict';
import {directoryIndex, schoolKeys, oneTown, publishedPlaces, placeOptions} from '../web/community.mjs';

const row=(province,city)=>({province,city});
test('Require a single published community and province, never a fuzzy name or private fields',()=>{
  const index=directoryIndex([['BC','Langley'],['QC','Montréal'],['ON','Ottawa']]);
  assert.deepEqual(index.get(oneTown([row('QC','MONTREAL')])),{province:'QC',community:'Montréal'});
  assert.equal(index.get(oneTown([row('BC','LANGLEY'),row('BC','Langley')])).community,'Langley');
  for(const rows of [[],[row('ON','Langley')],[row('BC','Fort Langley')],[row('ON','Ottawa'),row('BC','Langley')],
      [row('BC','Langley'),row('BC','Fort Langley')],[row('ON','123 Some Street')],[{province:'BC',address:'Langley'}]]) {
    assert.equal(index.get(oneTown(rows)),undefined);
  }
});

test('A named community can be selected among wider matches without guessing across provinces',()=>{
  assert.equal(oneTown([row('BC','Langley'),row('BC','Fort Langley')],'Langley'),'BC|LANGLEY');
  assert.equal(oneTown([row('BC','Langley'),row('BC','Fort Langley')],'Lang'),'');
  assert.equal(oneTown([row('BC','Richmond'),row('ON','Richmond')],'Richmond'),'');
  assert.equal(directoryIndex([['AB','CALGARY'],['AB','Calgary']]).get('AB|CALGARY').community,'Calgary');
});

test('Suggestions separate nearby addresses, homonyms and other published communities',()=>{
  const places=publishedPlaces([row('BC','LANGLEY'),row('BC','Langley'),row('BC','Fort Langley'),row('BC','Langley, BC'),
    row('ON','Richmond'),row('BC','Richmond'),row('QC','Montréal'),row('NS','123 Halifax St'),row('NS',''),
    {province:'ON',name:'Langley Children',city:'Toronto'}]);
  const keys=(q,province)=>placeOptions(places,q,province).map(o=>o.key);
  assert.deepEqual(keys('langley'),['bc-langley','bc-fort-langley']);
  assert.deepEqual(keys('Richmond'),['bc-richmond','on-richmond']);
  assert.deepEqual(keys('Ri','ON'),['on-richmond']);
  assert.deepEqual(keys('montreal'),['qc-montreal']);
  assert.deepEqual(keys('halifax'),[]);
  assert.deepEqual(keys('Langley #1'),[]);
  assert.deepEqual(keys('L'),[]);
  assert.equal(placeOptions(places,'Langley')[0].city,'Langley');
});

test('Selected community links retain only matched directory spellings and respect province boundaries',()=>{
  const toronto=[row('ON','Toronto.'),row('ON','Toronto')];
  const school=directoryIndex([['ON','Toronto'],['BC','Fort St. James'],['BC','Fort St James']]);
  const destinations=(rows,selection)=>schoolKeys(rows,'',selection).map(key=>school.get(key)?.community).filter(Boolean);
  assert.deepEqual(destinations(toronto,'on-toronto'),['Toronto']);
  assert.deepEqual(destinations(toronto,'bc-toronto'),[]);
  const fort=[row('BC','FORT ST. JAMES'),row('BC','Fort St James'),row('BC','Fort St James')];
  assert.deepEqual(destinations(fort,'bc-fort-st-james'),['Fort St James','Fort St. James']);
  assert.deepEqual(destinations([...fort,row('ON','Fort St. James')],'bc-fort-st-james'),[]);
  assert.deepEqual(schoolKeys(fort,'',''),[]);
  assert.deepEqual(schoolKeys([], '123 Personal Street','on-toronto'),[]);
});
