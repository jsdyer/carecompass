import test from 'node:test';
import assert from 'node:assert/strict';
import {ontarioCapacityLookup, providerLookup} from '../web/model.mjs';
import {comparisonFacts} from '../web/compare.mjs';

const row = {province:'BC',ages:{},programs:{},operating:{},hours:'Not supplied'};

test('comparison distinguishes missing ages, broad groups and precise age ranges', () => {
  const mb = {...row, province:'MB', age_range:'Source groups: infant 0–2, nursery/preschool 2–6, school age 6–12'};
  assert.equal(comparisonFacts(mb)['Ages listed'], '');
  assert.equal(comparisonFacts({...mb, ages:{school:true}})['Ages listed'], 'School age');
  assert.equal(comparisonFacts({...row, ages:{under36:true}})['Ages listed'], 'Under 3');
  assert.equal(comparisonFacts({...row, ages:{under36:true}, age_range:'18 to 36 months'})['Ages listed'], '18 to 36 months');
});

test('opening comparisons require a real report date and a matching age flag', () => {
  const bc = {...row, vacancy:true, vacancy_updated:'2026-01-02', ages:{under36:true}, vacancy_by_age:{under36:true,school:true}};
  const report = details => comparisonFacts({...bc,...details},'2026-02-01')['Past opening report'];
  assert.match(report(), /2026.*Opening reported.*Under 3/);
  assert.doesNotMatch(report(), /Grade/);
  assert.match(report({vacancy:false}), /No opening marked$/);
  assert.equal(report({vacancy:null}), '');
  for (const date of [null,'2026-01-32','2026-02-02']) {
    assert.equal(report({vacancy_updated:date}), 'No verified report date');
  }
});

test('capacity, scheduled hours and programs stay separate from opening reports', () => {
  const facts = comparisonFacts({...row,capacity:0, operating:{weekend:true}, programs:{full_day:true}});
  assert.equal(facts['Licensed capacity'], '0');
  assert.equal(facts['Hours or days'], 'Weekends');
  assert.equal(facts.Programs, 'Full day');
  assert.equal(facts['Past opening report'], '');
});

test('Ontario centre capacity lookup preserves unknowns, supplied numbers and office distinctions', () => {
  const centre = {...row, province:'ON', type:'Child Care Centre', capacity:null,
    official_url:'https://example.org/?search=private'};
  const finder = 'https://www.earlyyears.edu.gov.on.ca/LCCWWeb/childcare/search.xhtml?lang=en&redirect=false';
  assert.equal(providerLookup(centre), finder);
  assert.equal(ontarioCapacityLookup(centre), finder);
  assert.equal(comparisonFacts(centre)['Licensed capacity'], '');
  for (const capacity of [0,12]) {
    assert.equal(comparisonFacts({...centre,capacity})['Licensed capacity'], String(capacity));
    assert.equal(ontarioCapacityLookup({...centre,capacity}), '');
  }
  assert.equal(ontarioCapacityLookup({...centre,type:'Home child care agency (office)'}), '');
  assert.equal(ontarioCapacityLookup({...centre,province:'AB'}), '');
});
