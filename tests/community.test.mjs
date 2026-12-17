import test from 'node:test';
import assert from 'node:assert/strict';
import {locationIndex, directoryIndex, schoolKeys, oneTown, publishedPlaces, placeOptions} from '../web/community.mjs';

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

test('City and province searches use published towns and do not alter the saved capture',()=>{
  const source=[row('BC','RICHMOND'),row('BC','Richmond - BC'),row('ON','Richmond'),
    row('ON','Richmond Hill'),row('ON','Toronto  Ontario'),row('QC','Montréal'),row('NS','HALIFAX')];
  const regions=[['BC','British Columbia'],['ON','Ontario'],['QC','Québec'],['NS','Nova Scotia']];
  const index=locationIndex(source,regions);
  for(const [query,key] of [['Richmond, BC','bc-richmond'],['Richmond B.C.','bc-richmond'],
      ['Richmond British Columbia','bc-richmond'],['Richmond ON','on-richmond'],['Toronto,Ontario','on-toronto'],
      ['Montreal Quebec','qc-montreal'],['Halifax Nova Scotia','ns-halifax']]) {
    assert.equal(index.qualifiedPlace(query)?.key,key,query);
  }
  for (const query of ['Richmond','Richmond, AB','Rich BC','1 Richmond Street, BC','Richmond Hills ON','V3A 4G4','Hands On']) {
    assert.equal(index.qualifiedPlace(query),undefined);
  }
  assert.equal(source[1].city,'Richmond - BC');
  assert.deepEqual(index.directory.map(r=>r.city),['RICHMOND','Richmond','Richmond','Richmond Hill','Toronto','Montréal','HALIFAX']);
  assert.equal(locationIndex([row('QC','Richmond BC')],regions).directory[0].city,'Richmond BC');
});
