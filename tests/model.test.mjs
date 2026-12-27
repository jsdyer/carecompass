import test from 'node:test';import assert from 'node:assert/strict';import {latestOpening,ageResults,openingGroup,contactCounts,localityKey,presentText,presentAddress,compareProviders,phoneContact,phoneParts,matches,loadSaved,saveEntries,csv,safeURL,vacancyLabel} from '../web/model.mjs';
const row={id:'ns-123',province:'NS',name:'A New Provider',address:'15 Main Street',city:'Halifax',postal:'B3J 1A1',phone:'902',ages:{under36:true,preschool:null},programs:{full_day:true},operating:{weekend:null},vacancy:null};
test('arbitrary provider and postal input are searched without a preset whitelist',()=>{assert.ok(matches(row,{q:'new provider'}));assert.ok(matches(row,{q:'b3j1a1'}));assert.ok(!matches(row,{q:'elsewhere'}));});
test('unknown service and vacancy never pass a positive filter',()=>{assert.ok(matches(row,{age:'under36'}));assert.ok(!matches(row,{age:'preschool'}));assert.ok(!matches(row,{hours:'weekend'}));assert.ok(matches(row,{vacancy:'unknown'}));assert.ok(!matches(row,{vacancy:'reported'}));assert.equal(vacancyLabel(row),'');});
test('shortlist persists explicitly, rejects invalid structures and reports quota failures',()=>{let value;const s={getItem:()=>value,setItem:(k,v)=>value=v};assert.deepEqual(loadSaved(s),{});const saved={'ns-123':{status:'Waitlisted',note:'Call Tuesday'}};assert.ok(saveEntries(s,saved));assert.equal(loadSaved(s)['ns-123'].note,'Call Tuesday');assert.equal(saveEntries({setItem(){throw Error('quota');}},saved),false);assert.deepEqual(loadSaved(null),{});value='[]';assert.deepEqual(loadSaved(s),{});});
test('safe external URLs and exported notes cannot become script/formula content',()=>{assert.equal(safeURL('javascript:alert(1)'),'');assert.equal(safeURL('https://user:password@example.com'),'');assert.equal(safeURL('https://example.com'),'https://example.com/');assert.match(csv([row],{'ns-123':{status:'To contact',note:'=SUM(1,2)'}}),/"'=SUM\(1,2\)"/);});
test('community links match source locality and province rather than address words',()=>{
  assert.ok(matches({...row,province:'BC',city:'  Langley,BC'}, {community:'bc-langley'}));
  assert.ok(!matches({...row,province:'BC',city:'Fort Langley'}, {community:'bc-langley'}));
  assert.ok(!matches({...row,address:'15 Halifax Road',city:'Bedford'}, {community:'ns-halifax'}));
  assert.ok(!matches(row, {age:'infant'}));
  assert.ok(matches({...row,ages:{infant:true,toddler:false}}, {age:'infant',community:'ns-halifax'}));
});

test('bilingual New Brunswick listings are searchable and shortlist notes survive a reload', () => {
  const facility = {...row, id:'nb-2817', province:'NB', name:'Garderie Étoile', city:'Tracadie, NB'};
  assert.ok(matches(facility, {q:'garderie etoile', community:'nb-tracadie', province:'NB'}));
  const storage = {getItem:() => JSON.stringify({'nb-2817':{note:'Ask about September'}})};
  assert.equal(loadSaved(storage)['nb-2817'].note, 'Ask about September');
});

test('language of service includes bilingual NB providers and excludes other source meanings', () => {
  const english = {...row, province:'NB', languages:'English'};
  const bilingual = {...english, languages:'Bilingual'};
  assert.ok(matches(english, {language:'english'}));
  assert.ok(!matches(english, {language:'french'}));
  for (const language of ['english','french','bilingual']) assert.ok(matches(bilingual, {language}));
  assert.ok(!matches({...row,province:'BC',languages:'French'}, {language:'french'}));
  assert.ok(!matches(row, {language:'english'}));
  assert.ok(matches(row, {language:''}));
});

test('published vacancy status distinguishes a negative indicator, an unknown and its source date', () => {
  assert.equal(vacancyLabel({...row,vacancy:null,vacancy_updated:'Unknown'}),'');
  assert.equal(vacancyLabel({...row,vacancy:false,vacancy_updated:'Unknown'}),'No opening marked in the provincial directory');
  assert.match(vacancyLabel({...row,province:'BC',vacancy:true,vacancy_updated:'2026-08-07'}), /^Opening indicated in the B.C. directory · Vacancy information dated Aug\.? 7, 2026$/);
  assert.equal(vacancyLabel({...row,province:'BC',vacancy:false,vacancy_updated:'2026-02-30'}),'No opening marked in the B.C. directory');
  assert.ok(matches({...row,vacancy:false}, {vacancy:'unmarked'}));
  assert.ok(!matches({...row,vacancy:null}, {vacancy:'unmarked'}));
});
test('Canadian phone presentation includes extension and keeps unsupported contacts as source text', () => {
  assert.deepEqual(phoneContact('+1 (604) 555-0123 ext. 912'),{label:'(604) 555-0123 ext. 912',href:'tel:+16045550123;ext=912'});
  assert.equal(phoneContact('1-902-555-0111').label,'(902) 555-0111');
  assert.deepEqual(phoneParts('work 250-555-0111 ext: 42, cell 2505550112').map(part=>part.href || part.label),
    ['work ','tel:+12505550111;ext=42',', cell ','tel:+12505550112']);
  assert.equal(phoneContact('Call either 223-11 or 333-22').href,'');
});
test('sort ignores leading punctuation and presentation preserves acronyms, spelling and casing', () => {
  const examples=['“Zulu”','ʔaq̓amnik̓ Daycare','"My Friends"','ABC'].map((name,i)=>({name,city:'Here',id:'bc-'+i}));
  assert.ok(examples.sort(compareProviders).findIndex(row=>row.name==='"My Friends"') > examples.findIndex(row=>row.name==='ABC'));
  const words={DAYCARE:'Daycare',CENTRE:'Centre',AVE:'Ave'};
  assert.equal(presentText('CEFA DAYCARE CENTRE',words),'CEFA Daycare Centre');
  assert.equal(presentText('ʔaq̓amnik̓ Daycare',words),'ʔaq̓amnik̓ Daycare');
  assert.equal(presentText('ABC-DAYCARE',words),'ABC-DAYCARE');
  assert.equal(presentAddress('5 CLARK AVE, SURREY, V3X4A5',new Map([['SURREY','Surrey']]),words),'5 CLARK Ave, Surrey, V3X 4A5');
});
test('Ontario language tokens preserve overlapping English and French without interpreting BC additional languages', () => {
  const on={...row,province:'ON',languages:'English, French, Other, Spanish'};
  assert.ok(matches(on, {language:'french'}));
  assert.ok(matches(on, {language:'bilingual'}));
  assert.ok(!matches({...on,languages:'French'}, {language:'bilingual'}));
  assert.ok(!matches({...on,province:'BC'}, {language:'english'}));
  assert.ok(matches({...on,province:'MB',languages:'Bilingual'}, {language:'french'}));
  assert.ok(!matches({...on,province:'MB',languages:'English'}, {language:'french'}));
});

test('accented Québec city names and alternate B.C. registry spelling remain searchable', () => {
  assert.ok(matches({...row,city:'Montréal',name:'Étoile'}, {q:'Montreal'}));
  assert.ok(matches({...row,name:"'CCAA' Infant and Toddler Child Care Centre"}, {q:'CCAA Infant'}));
  assert.ok(matches({...row,name:'ʔaq̓amnik̓ Daycare',source_name:"'AQ'AMNIK DAYCARE"}, {q:"'AQ'AMNIK"}));
});
test('territorial names accept unaccented searches and old captures retain unknown fields', () => {
  const row = {id:'nt-example', province:'NT', name:'Example', city:'Délı̨ne', address:'Délı̨ne, NT',
    postal:'', ages:{}, programs:{}, operating:{}, vacancy:null};
  assert.equal(localityKey('Délı̨ne'), 'deline');
  assert.equal(matches(row, {q:'Deline', province:'NT', community:'nt-deline'}), true);
  assert.equal(matches(row, {q:'Deline', age:'infant'}), false);
  assert.equal(matches(row, {q:'Deline', vacancy:'reported'}), false);
});

test('PEI and Saskatchewan francophone categories do not imply English service', () => {
  for (const province of ['PE','SK']) {
    assert.ok(matches({...row,province,languages:'French'}, {language:'french'}));
    assert.ok(!matches({...row,province,languages:'French'}, {language:'bilingual'}));
    assert.ok(!matches({...row,province,languages:''}, {language:'english'}));
  }
});

test('contact filters keep email-only providers discoverable and never infer a phone',()=>{
  const emailOnly={...row,phone:'',email:'care@example.ca'};
  assert.equal(matches(emailOnly,{contact:'phone'}),false);
  assert.equal(matches(emailOnly,{contact:'email'}),true);
  assert.equal(matches(row,{contact:'phone'}),true);
  assert.equal(matches(row,{contact:'email'}),false);
  assert.equal(matches({...row,email:'invalid'},{contact:'email'}),false);
});

test('shortlist includes public email and separate finder credit for Ontario numbers',()=>{
  const records=[{...row,source:'on',phone:'(613) 555-0123',email:'care@example.ca'}];
  const file=csv(records,{[row.id]:{}},[{id:'on',phone_credit:'Ontario finder',phone_checked_at:'2026-12-06',phone_terms:'https://example.ca/'}]);
  assert.match(file,/care@example.ca/);
  assert.match(file,/Ontario finder Checked 2026-12-06/);
});

test('contact shortcuts count overlapping listings and preserve unknown vacancy status',()=>{
  assert.deepEqual(contactCounts([row,{phone:'  ',email:'abc@example.ca',vacancy:false},
    {phone:'123',email:'abc@example.ca',vacancy:true},{}]),{phone:2,email:2,reported:1,unknown:2});
});

import {callGroups,followUps,inquiry,vacancyDays,validDay} from '../web/model.mjs';
test('shortlist keeps age matches first, then reachable contacts and newest reports',()=>{
  const provider=(id,age,date,phone)=>({...row,id,ages:{under36:age},vacancy:true,vacancy_updated:date,phone});
  const shared=provider('bc-a',null,'2026-10-10','604.555.0123');
  const latest=provider('bc-b',true,'2026-09-30','1 (604) 555-0123');
  const older=provider('bc-c',true,'2026-01-01','6045550123 ext 10');
  const excluded=provider('bc-d',false,'2026-11-09','6045550123 ext 20');
  const missing=provider('bc-e',null,'','');
  const empty=provider('bc-f',null,'','');
  const groups=callGroups([older,shared,empty,excluded,latest,missing],'under36','2026-12-13');
  assert.deepEqual(groups.map(group=>group.map(item=>item.row.id)),[['bc-b','bc-a'],['bc-c'],['bc-e'],['bc-f'],['bc-d']]);
  assert.equal(groups[0][1].ageFit,1);
  assert.equal(groups[0][1].days,64);
  assert.equal(vacancyDays({...shared,vacancy:null},'2026-12-13'),null);
  assert.equal(vacancyDays(shared,'2026-09-10'),null);
  assert.equal(vacancyDays({...shared,vacancy_updated:'2026-02-31'},'2026-12-13'),null);
  const multi='6045550111, 6045550112';
  assert.equal(callGroups([{...shared,phone:multi},{...latest,phone:multi}],'','2026-12-13').length,2);
});
test('recorded outcomes are distinct from directory vacancies and can be exported privately',()=>{
  const storage={getItem:()=>JSON.stringify({
    'ns-123':{note:'Private',reply:'No space',replyDate:'2026-12-03',followUp:'2027-01-01'},
    'ns-abc':{reply:'Unknown choice',replyDate:'2026-10-09',followUp:'2026-02-29'},
    'ns-def':{followUp:'2026-12-22'}
  })};
  const saved=loadSaved(storage);
  assert.equal(saved['ns-abc'].reply,'');
  assert.equal(saved['ns-abc'].replyDate,'');
  assert.equal(saved['ns-abc'].followUp,'');
  assert.deepEqual(followUps([row,{...row,id:'ns-abc'},{...row,id:'ns-def'}],saved).map(r=>r.id),['ns-def','ns-123']);
  assert.equal(vacancyLabel(row),'');
  assert.match(csv([row],saved),/"No space","2026-12-03","2027-01-01"/);
  assert.equal(validDay('2028-02-29'),'2028-02-29');
  assert.match(inquiry('Preschool age','2027-03'),/Preschool age group starting in March 2027/);
  assert.doesNotMatch(inquiry('','2027-15'),/starting in|Private|No space/);
});

test('a missing age is separate from a positive listing and an explicit negative',()=>{
  const rows = [true,null,false,undefined].map((flag,i)=>({...row,id:'bc-'+i,ages:{preschool:flag}}));
  const group = ageResults(rows,{age:'preschool'});
  assert.deepEqual(group.listed,[rows[0]]);
  assert.deepEqual(group.ask,[rows[1],rows[3]]);
  assert.deepEqual(ageResults(rows,{}),{listed:rows,ask:[],openings:[]});
  const infants = [true,false,null].map((flag,i)=>({...row,id:'bc-'+i,ages:{under36:flag}}));
  assert.deepEqual(ageResults(infants,{age:'infant'}).ask,[infants[0],infants[2]]);
});

test('providers to ask must pass the same location, contact, service and shortlist filters',()=>{
  const base={...row,ages:{},operating:{weekend:true},languages:'French',province:'NB'};
  const rows=[base,...[{phone:''},{postal:''},{city:'Elsewhere'},{province:'NS'},{id:'nb-other'},
    {languages:'English'},{vacancy:true},{programs:{}},{operating:{}}].map(p=>({...base,...p}))];
  const filters={province:'NB',community:'nb-halifax',q:'B3J',contact:'phone',age:'school',language:'french',
    program:'full_day',hours:'weekend',vacancy:'unknown',saved:[base.id]};
  assert.deepEqual(ageResults(rows,filters),{listed:[],ask:[base],openings:[]});
});

test('dated opening reports require a matching B.C. listing and service-specific opening',()=>{
  const base={...row,province:'BC',vacancy:true,vacancy_updated:'2026-01-15',vacancy_by_age:{under36:true}};
  const later={...base,id:'bc-later',vacancy_updated:'2026-03-21'};
  const rows=[base,later,...[{vacancy_by_age:{preschool:true}},{vacancy_by_age:null},
    {ages:{under36:null}},{ages:{under36:false}},{province:'ON'},{vacancy:false},
    {vacancy:null},{vacancy_updated:'2026-02-29'},{vacancy_updated:null}].map(p=>({...base,...p}))];
  assert.deepEqual(ageResults(rows,{age:'under36'}).openings,[later,base]);
  assert.deepEqual(ageResults(rows,{age:'under36',vacancy:'unmarked'}).openings,[]);
  assert.equal(openingGroup(base,'under36'),'Under 3 years');
  const older={...base,ages:{preschool:true,school:true},vacancy_by_age:{licensed_preschool:true,school:true}};
  assert.equal(openingGroup(older,'school'),'Grade 1 to age 12');
  assert.equal(openingGroup(older,'preschool'),'Licensed preschool');
  assert.equal(openingGroup({...older,vacancy_by_age:{preschool:true}},'preschool'),'Ages 3 to 5');
});

test('The latest positive report excludes negatives, invalid dates, future dates and unknowns',()=>{
  const report={vacancy:true,vacancy_updated:'2026-07-31'};
  const other=[{...report,vacancy_updated:'2027-01-01'},{...report,vacancy_updated:'2026-09-31'},
    {vacancy:false,vacancy_updated:'2026-10-01'},{vacancy:null,vacancy_updated:'2026-10-02'}];
  assert.equal(latestOpening(other,'2026-12-16'),'');
  assert.equal(latestOpening([report,...other,{...report,vacancy_updated:'2026-08-07'}],'2026-12-16'),'2026-08-07');
});

test('A Saskatchewan call sheet distinguishes the old phone check from a new directory date',()=>{
  const prior={...row,province:'SK',source:'sk',id:'sk-centre',phone:'306-555-0111',
    phone_checked_at:'2026-12-14T07:42:53Z',contact_note:'Earlier public number'};
  const file=csv([prior],{[prior.id]:{}});
  assert.match(file,/"Earlier phone check \(UTC\)","Contact note"/);
  assert.match(file,/"2026-12-14","Earlier public number"/);
});

test('Legacy NWT profile links open the new directory, preserving saved evidence',async()=>{
  const {providerLookup}=await import('../web/model.mjs');
  for(const path of ['content/example','node/123','example.org']){
    const official_url='https://www.ece.gov.nt.ca/en/'+path;
    const row={province:'NT',official_url};
    assert.equal(providerLookup(row),'https://gnwt.ca/elcc/licensed-programs');
    assert.equal(row.official_url,official_url);
  }
  const official_url='https://gnwt.ca/childcare-establishment/example';
  assert.equal(providerLookup({province:'NT',official_url}),official_url);
  assert.equal(providerLookup({province:'NT',official_url:'javascript:alert(0)'}),'');
});

import {postalSearch,postalCoverage} from '../web/model.mjs';
test('postal coverage uses the loaded edition and distinguishes partial and missing codes',()=>{
  assert.equal(postalSearch(' v3a 4g4 '),'V3A4G4');
  assert.equal(postalSearch('R3C'),'R3C');
  for (const name of ['Vancouver','H2','A1D','12 Main St','V3A 4']) assert.equal(postalSearch(name),'');
  const rows = [row,{province:'MB',postal:'R3C'}, {province:'NL'}, {province:'NS',postal:''}];
  assert.deepEqual(postalCoverage(rows,'',6),{total:4,covered:1,missing:['MB','NL']});
  assert.deepEqual(postalCoverage(rows,'',3),{total:4,covered:2,missing:['NL']});
  assert.deepEqual(postalCoverage(rows,'NS',6),{total:2,covered:1,missing:[]});
  assert.deepEqual(postalCoverage([...rows,{province:'NL',postal:'A1A 1A1'}],'',6).missing,['MB']);
});
test('postal searches do not leak across postal boundaries, addresses or provider names',()=>{
  for (const [code,other] of [['C1A','L0C 1A0'],['X1A','T6X 1A4']]) {
    assert.equal(matches({...row,postal:other},{q:code}),false);
    assert.equal(matches({...row,name:code,postal:'',address:other},{q:code}),false);
    assert.equal(matches({...row,postal:code+' 1K4'},{q:code.toLowerCase()}),true);
    assert.equal(matches({...row,postal:code},{q:code+' 1K4'}),false);
    assert.equal(matches({...row,postal:code+' 1K4'},{q:code,province:'BC'}),false);
  }
});

test('a capture index preserves free-text, postal, community, age and shortlist semantics', async ()=>{
  const {searchIndex}=await import('../web/model.mjs');
  const other={...row,id:'qc-2',name:'Crèche des Îles',province:'QC',city:'Montréal',postal:'H2X 1A1',ages:{}};
  const rows=[row,other], original=structuredClone(rows);
  const index=searchIndex(rows);
  for(const filters of [{q:'îles'}, {q:'creche'}, {q:'b3j-1a1'}, {q:'H2X'}, {q:'1A1'},
    {community:'qc-montreal'}, {q:'montreal',saved:[other.id]}, {age:'under36'}, {saved:[]}]){
    assert.deepEqual(ageResults(rows,filters,index),ageResults(rows,filters));
  }
  assert.deepEqual(rows,original);
  assert.deepEqual(ageResults([{...row,name:'Updated'}],{q:'Updated'},index).listed.map(x=>x.id),[row.id]);
});

test('Ontario after-hours options intersect with licence type and keep missing options unknown', () => {
  const centre = {...row, province:'ON', type:'Child Care Centre', operating:{overnight:true}};
  const agency = {...centre, type:'Home child care agency (office)', operating:{weekend:true,overnight:true}};
  const rows = [centre, agency, {...centre,province:'BC'}, {...centre,operating:{}}];
  const others = [false, null, undefined].map(weekend=>({...centre, operating:{overnight:true,weekend}}));
  others.push({...centre, operating:{weekend:true}},{...centre, operating:{both:true}});
  assert.deepEqual(ageResults([...rows,...others],{hours:'both',province:'ON'}).listed,[agency]);
  assert.deepEqual(ageResults(rows,{hours:'both',licence:'centre'}).listed,[]);
  assert.deepEqual(ageResults(rows,{hours:'overnight',licence:'centre'}).listed,[centre]);
  assert.deepEqual(ageResults(rows,{hours:'weekend',licence:'agency'}).listed,[agency]);
  assert.deepEqual(ageResults(rows,{hours:'weekend',licence:'centre'}).listed,[]);
  assert.deepEqual(ageResults(rows,{hours:'overnight',province:'ON'}).listed,[centre,agency]);
  assert.deepEqual(ageResults(rows,{hours:'overnight',licence:'other'}).listed,[]);
});
