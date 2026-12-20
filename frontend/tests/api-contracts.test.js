import test from 'node:test';
import assert from 'node:assert/strict';
import {apiProfile,tripRequest} from '../src/apiContracts.js';

test('trip payload uses the Lambda field names and canonical profiles',()=>{
  const payload=tripRequest({station:'DR',date:'2026-12-20',fromPf:'8',toPf:'12',
    fromPosition:'front',toPosition:'rear',profile:'luggage',familiar:false,sensitivity:'cautious',
    email:'',telegramOn:false},{no:'12124',time:'23:50'},{no:'11007',time:'00:30'});
  assert.equal(payload.transfer_station,'DR');
  assert.equal(payload.leg1_train,'12124');
  assert.equal(payload.leg2_train,'11007');
  assert.equal(payload.profile,'heavy_luggage');
  assert.equal(payload.leg2_dep_epoch-payload.scheduled_arr_epoch,40*60);
  assert.equal(apiProfile('light'),'solo');
  assert.equal(apiProfile('lift_only'),'lift_only');
  assert.throws(()=>tripRequest({date:'2026-12-20'},{time:'—'},{time:'12:00'}));
});
