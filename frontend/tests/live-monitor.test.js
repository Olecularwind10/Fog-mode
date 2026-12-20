import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {evaluateLivePoll, estimatedBuffer} from '../src/commuter/liveDecision.js';
import {journeyTimes, readRun, evaluateSample, fetchMonitorSample} from '../src/commuter/lokoMonitor.js';

const fixtures=JSON.parse(readFileSync(new URL('./decision-parity.json',import.meta.url),'utf8'));

test('replay and commuter profile names share transfer estimates',()=>{
  assert.deepEqual(estimatedBuffer('0','1','solo',true),estimatedBuffer('0','1','light',true));
  assert.deepEqual(estimatedBuffer('2','6','heavy_luggage',false),estimatedBuffer('2','6','luggage',false));
  assert.ok(estimatedBuffer('2','6','senior',true).mu_buf_min>estimatedBuffer('2','6','light',true).mu_buf_min);
});
test('browser risk outputs agree with Python decision engine',()=>{
  for(const rows of fixtures) {
    let state;
    for(const {input,expected} of rows) {
      const result=evaluateLivePoll({...input,prev_state:state});
      for(const key of ['p_miss','margin_min','sigma_eff','feed_stale','next_poll_min','velocity_v_d','projected_drift_min'])
        assert.equal(result[key],expected[key],key);
      assert.equal(result.alert_state,expected.state);
      state=result.state;
    }
  }
});

test('Kota run dates use origin days and handle overnight transfers',()=>{
  const times=journeyTimes({date:'2026-12-20'},
    {arr_time:'02:15',day_num:3},{dep_time:'02:45',day_num:2});
  assert.equal(times.firstDate,'2026-12-18');
  assert.equal(times.secondDate,'2026-12-19');
  assert.equal(times.departure-times.arrival,30);
  const overnight=journeyTimes({date:'2026-12-20'},
    {arr_time:'23:50',day_num:2},{arr_time:'23:55',dep_time:'00:20',day_num:2});
  assert.equal(overnight.departure-overnight.arrival,30);
  assert.equal(overnight.secondDate,'2026-12-19');
});

test('live stop data is validated and missing delays are not treated as zero',()=>{
  const stop={station_code:'KOTA',sch_arrival_tm:6000,actual_arrival_tm:6300,platform:'3'};
  const response={running_status:'running',days_schedule:[stop],lastUpdateIsoDate:'2026-12-20T02:02:00+05:30'};
  const run=readRun(response,'KOTA','arrival',100);
  assert.equal(run.delay,5);
  assert.throws(()=>readRun(response,'KOTA','arrival',200),/different service date/);
  assert.throws(()=>readRun({error:'Not running'},'KOTA','arrival',100),/Not running/);
  assert.equal(readRun({...response,days_schedule:[{...stop,departed:true}]},'KOTA','departure',100).departed,true);
  assert.equal(readRun({...response,days_schedule:[{station_code:'KOTA'}]},'KOTA','arrival',100).delay,null);
});

test('live platform changes use a fallback buffer even without a map',()=>{
  const settings={fromPf:'1',toPf:'2',profile:'light',familiar:true,sensitivity:'balanced'};
  const now=6000000;
  const trip=evaluateSample({times:{arrival:100,departure:130},
    incoming:{status:'running',delay:10,updatedAt:now,platform:'3'},
    outgoing:{platform:'8'}},settings,{mu_buf_min:1,sigma_buf_min:1},now);
  assert.equal(trip.platform_changed,true);
  assert.equal(trip.margin_min,Number((130-100-10-estimatedBuffer('3','8','light',true).mu_buf_min).toFixed(2)));
  assert.equal(trip.source,'Live estimate');
});

test('uses a fresh outgoing departure estimate but ignores an old one',()=>{
  const settings={fromPf:'1',toPf:'2',profile:'light',familiar:true};
  const now=6000000;
  const sample={times:{arrival:100,departure:130},
    incoming:{status:'running',delay:0,updatedAt:now,platform:'1'},
    outgoing:{status:'running',delay:16,updatedAt:now,platform:'2'}};
  const fresh=evaluateSample(sample,settings,null,now);
  const old=evaluateSample({...sample,outgoing:{...sample.outgoing,updatedAt:now-600000}},settings,null,now);
  assert.equal(fresh.departure_delay_min,16);
  assert.equal(old.departure_delay_min,0);
  assert.equal(fresh.margin_min-old.margin_min,16);
  assert.equal(fresh.journey.departure.estimatedAt,146*60000);
  assert.equal(old.journey.departure.stale,true);
});

test('exposes a departed Train 2 status with its actual live departure time',()=>{
  const settings={fromPf:'1',toPf:'2',profile:'light',familiar:true};
  const now=6000000;
  const sample={times:{arrival:100,departure:130},
    incoming:{status:'running',delay:0,updatedAt:now,platform:'1'},
    outgoing:{status:'running',delay:16,updatedAt:now,platform:'2',departed:true}};
  const trip=evaluateSample(sample,settings,null,now);
  assert.equal(trip.journey.departure.departed,true);
  assert.equal(trip.journey.departure.estimatedAt,146*60000);
});

test('fetches both origin-dated runs and updates risk from the incoming delay',async()=>{
  const settings={date:'2026-12-20',station:'KOTA',fromPf:'1',toPf:'3',profile:'light',familiar:true};
  const first={no:'12969',arr_time:'02:15',day_num:3};
  const second={no:'14814',dep_time:'02:45',day_num:2};
  const times=journeyTimes(settings,first,second), calls=[];
  const original=globalThis.fetch;
  globalThis.fetch=async (url,options)=>{
    if(url.endsWith('/api/v1/station/live'))return {ok:true,json:async()=>({trains:[]})};
    const body=JSON.parse(options.body); calls.push(body);
    const incoming=body.train_number===first.no;
    const kind=incoming?'arrival':'departure';
    const stop={station_code:'KOTA',platform:incoming?'1':'3',
      [`sch_${kind}_tm`]:(incoming?times.arrival:times.departure)*60,
      [`delay_in_${kind}`]:incoming?12:0};
    return {ok:true,json:async()=>({running_status:'running',days_schedule:[stop],
      lastUpdateIsoDate:'2026-12-20T02:02:00+05:30'})};
  };
  try {
    const sample=await fetchMonitorSample(settings,first,second);
    assert.deepEqual(calls,[{train_number:'12969',date:'2026-12-18'},
      {train_number:'14814',date:'2026-12-19'}]);
    const now=Date.parse('2026-12-20T02:02:00+05:30');
    const delayed=evaluateSample(sample,settings,null,now);
    const onTime=evaluateSample({...sample,incoming:{...sample.incoming,delay:0}},settings,null,now);
    assert.ok(delayed.p_miss>onTime.p_miss);
    assert.equal(delayed.margin_min,Number((30-12-estimatedBuffer('1','3','light',true).mu_buf_min).toFixed(2)));
  } finally {globalThis.fetch=original}
});

test('prefers newer station arrival ETA and preserves it when Train 2 status fails',async()=>{
  const settings={date:'2026-12-20',station:'KTST',fromPf:'1',toPf:'3',profile:'light',familiar:true};
  const first={no:'90001',arr_time:'11:55',day_num:2};
  const second={no:'90002',dep_time:'14:00',day_num:1};
  const times=journeyTimes(settings,first,second);
  const original=globalThis.fetch;
  globalThis.fetch=async (url,options)=>{
    if(url.endsWith('/api/v1/station/live'))return {ok:true,json:async()=>({trains:[{
      number:first.no,live_data:{train_no:first.no,scheduled_arrival:'2026-12-20T11:55:00+05:30',
        actArr:'13:05, 20 Dec',last_update_isodate:'2026-12-20T12:12:21+05:30',platform:'4'}
    }]})};
    const body=JSON.parse(options.body);
    if(body.train_number===second.no)return {ok:true,json:async()=>({error:'No live status'})};
    return {ok:true,json:async()=>({running_status:'running',days_schedule:[{
      station_code:'KTST',sch_arrival_tm:times.arrival*60,
      actual_arrival_tm:times.arrival*60+112*60,delay_in_arrival:112
    }],lastUpdateIsoDate:'2026-12-20T12:12:00+05:30'})};
  };
  try {
    const sample=await fetchMonitorSample(settings,first,second);
    assert.equal(sample.incoming.delay,70);
    assert.equal(sample.incoming.platform,'4');
    assert.equal(sample.errors.outgoing,'No live status');
    assert.equal(sample.outgoing.status,'unknown');
  } finally {globalThis.fetch=original}
});
