import {fetchLokoTrainStatus, getLokoStop} from '../replay/lokoApi.js';
import {estimatedBuffer, evaluateLivePoll} from './liveDecision.js';

export function clockMinutes(value) {
  if(typeof value!=='string'||!/^\d{1,2}:\d{2}$/.test(value))return null;
  const [h,m]=value.split(':').map(Number);
  return h<24&&m<60?h*60+m:null;
}

export function addDays(date,days) {
  const d=new Date(date+'T12:00:00Z');
  if(!Number.isFinite(d.getTime()))throw new Error('Invalid journey date.');
  d.setUTCDate(d.getUTCDate()+days);
  return d.toISOString().slice(0,10);
}

function originDate(stationDate,train) {
  const day=Number(train.day_num);
  return Number.isInteger(day)&&day>=1?addDays(stationDate,1-day):stationDate;
}

export function journeyTimes(settings,first,second) {
  const arr=clockMinutes(first?.arr_time||first?.time);
  const dep=clockMinutes(second?.dep_time||second?.time);
  if(arr===null||dep===null)return null;
  const midnight=Date.parse(settings.date+'T00:00:00+05:30')/60000;
  if(!Number.isFinite(midnight))return null;
  const depDay=dep<=arr?1:0;
  const secondArrival=clockMinutes(second.arr_time);
  const crossesMidnight=secondArrival!==null&&dep<secondArrival?1:0;
  return {arrival:midnight+arr,departure:midnight+dep+depDay*1440,
    firstDate:originDate(settings.date,first),secondDate:originDate(addDays(settings.date,depDay-crossesMidnight),second)};
}

function numeric(value) {
  if(value===null||value===undefined||value==='')return null;
  const n=Number(value);
  return Number.isFinite(n)?n:null;
}

export function readRun(response,station,kind,scheduledMinute) {
  if(!response||response.error||response.success===false)
    throw new Error(String(response?.error||'No live train status was returned for this service date.').replace(/\bLoko\b/gi,'Live data'));
  const status=String(response.running_status||response['running status']||'unknown').toLowerCase();
  if(status==='cancelled')throw new Error('A selected train is cancelled. Choose another connection.');
  const stop=getLokoStop(response,station);
  if(!stop)throw new Error('This run has no stop at the selected station.');
  const scheduled=numeric(stop[`sch_${kind}_tm`]);
  if(scheduled!==null&&Math.abs(scheduled/60-scheduledMinute)>2)
    throw new Error('A different service date or timetable was returned at this station.');
  if(kind==='departure'&&(stop.departed===true||stop.departed===1))
    throw new Error('Train 2 has already departed the transfer station.');
  let delay=numeric(stop[`delay_in_${kind}`]);
  if(delay===null) {
    const actual=numeric(stop[`actual_${kind}_tm`]);
    if(actual!==null&&scheduled!==null)delay=(actual-scheduled)/60;
  }
  let updated=response.modified_at||response.lastUpdateIsoDate||'';
  if(/^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?$/.test(updated))updated+='+05:30';
  const timestamp=Date.parse(updated);
  return {status,stop,delay,updatedAt:Number.isFinite(timestamp)?timestamp:null,
    platform:stop.platform?String(stop.platform):null};
}

export async function fetchMonitorSample(settings,first,second) {
  const times=journeyTimes(settings,first,second);
  if(!times)throw new Error('The selected timetable is incomplete.');
  // One foreground request per selected run. Loko caches status for one minute.
  const results=await Promise.allSettled([
    fetchLokoTrainStatus(first.no,times.firstDate),fetchLokoTrainStatus(second.no,times.secondDate)
  ]);
  const runs=results.map((result,i)=>{
    if(result.status==='rejected')throw result.reason;
    return readRun(result.value,settings.station,i?'departure':'arrival',i?times.departure:times.arrival);
  });
  return {times,incoming:runs[0],outgoing:runs[1]};
}

export function evaluateSample(sample,settings,route,now,previous,isNewUpdate=true) {
  const {times,incoming,outgoing}=sample;
  const from=incoming.platform||settings.fromPf, to=outgoing.platform||settings.toPf;
  const matchesRoute=String(from)===String(settings.fromPf)&&String(to)===String(settings.toPf);
  const buffer=matchesRoute&&route?.mu_buf_min!=null&&route?.sigma_buf_min!=null?route:
    estimatedBuffer(from,to,settings.profile,settings.familiar);
  const confirmed=['running','end'].includes(incoming.status)&&incoming.delay!==null;
  const outgoingFresh=outgoing.updatedAt!=null&&now-outgoing.updatedAt<5*60000;
  const departureDelay=outgoing.status==='running'&&outgoingFresh&&outgoing.delay!==null?outgoing.delay:0;
  const stale=incoming.updatedAt===null?null:Math.max(0,(now-incoming.updatedAt)/60000);
  // A timetable/ETA without a confirmed live delay remains explicitly an estimate.
  const delay=confirmed?incoming.delay:(previous?.last_confirmed_delay_min??0);
  const result=evaluateLivePoll({now_min:now/60000,sched_arr_1_min:times.arrival,
    sched_dep_2_min:times.departure+departureDelay,...buffer,delay_min:delay,
    stale_min:stale,is_confirmed_ping:confirmed&&isNewUpdate&&stale!==null&&stale<5,
    sensitivity:settings.sensitivity,prev_state:previous});
  const next=result.next_poll_min;
  return {...result,source:confirmed&&stale!==null?'Live estimate':'Scheduled / unverified estimate',
    feed_stale:result.feed_stale||stale===null,platforms:[from,to],departure_delay_min:departureDelay,
    departure_estimate_stale:outgoing.status==='running'&&outgoing.delay!==null&&!outgoingFresh,
    journey:{
      arrival:{scheduledAt:times.arrival*60000,estimatedAt:confirmed?(times.arrival+delay)*60000:null,
        platform:incoming.platform,delay:confirmed?delay:null,updatedAt:incoming.updatedAt,
        stale:incoming.updatedAt==null||now-incoming.updatedAt>=5*60000},
      departure:{scheduledAt:times.departure*60000,
        estimatedAt:outgoing.status==='running'&&outgoing.delay!==null?(times.departure+outgoing.delay)*60000:null,
        platform:outgoing.platform,delay:outgoing.status==='running'?outgoing.delay:null,
        updatedAt:outgoing.updatedAt,stale:!outgoingFresh}
    },
    platform_changed:from&&to&&(String(from)!==String(settings.fromPf)||String(to)!==String(settings.toPf)),
    next_poll_at:next&&now/60000<times.departure+departureDelay+5?new Date(now+next*60000).toISOString():null};
}
