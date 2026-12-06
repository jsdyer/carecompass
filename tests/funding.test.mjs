import test from 'node:test';
import assert from 'node:assert/strict';
import {split} from '../web/bc-child-care-funding/model.mjs';

test('fee reduction replaces part of the fee without double counting',()=>{
  assert.deepEqual(split(158700,12,90000,20000),
    {total:1904400,reduction:90000,due:68700,program:1080000,families:824400});
});
test('floor, exact threshold and cents',()=>{
  assert.equal(split(95001,1,90000,20000).due,20000);
  assert.equal(split(20000,1,90000,20000).program,0);
  assert.equal(split(110000,1,90000,20000).program,90000);
  assert.equal(split(110001,1,90000,20000).due,20001);
});
test('reject unsupported amounts and counts',()=>{
  for(const args of [[19999,1],[20000,0],[20000,1.5],[NaN,1],[Number.MAX_SAFE_INTEGER,2]])
    assert.equal(split(...args,90000,20000),null);
});
