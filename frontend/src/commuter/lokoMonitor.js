import {fetchLokoStationLive, fetchLokoTrainStatus, getLokoStop} from '../replay/lokoApi.js';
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

function originDate(stationDate,train,kind) {
  const day=Number(train[`${kind}_day_num`]??train.day_num);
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
    firstDate:originDate(settings.date,first,'arr'),
    secondDate:originDate(addDays(settings.date,depDay-crossesMidnight),second,'dep')};
}

function numeric(value) {
  if(value===null||value===undefined||value==='')return null;
  const n=Number(value);
  return Number.isFinite(n)?n:null;
}

function stationArrival(response,trainNo,scheduledAt) {
  const entry=response?.trains?.find(train=>
    String(train.number||train.live_data?.train_no||'')===String(trainNo));
  const live=entry?.live_data;
  const feedScheduledAt=Date.parse(live?.scheduled_arrival||'');
  const updatedAt=Date.parse(live?.last_update_isodate||'');
  if(!live||live.cancelled||!Number.isFinite(feedScheduledAt)||!Number.isFinite(updatedAt)||
    Math.abs(feedScheduledAt-scheduledAt)>2*60000)return null;
  const match=String(live.actArr||'').match(/^(\d{1,2}):(\d{2}),\s*(\d{1,2})\s+([A-Za-z]{3})(?:\s+(\d{4}))?$/);
  if(!match)return null;
  const months={Jan:0,Feb:1,Mar:2,Apr:3,May:4,Jun:5,Jul:6,Aug:7,Sep:8,Oct:9,Nov:10,Dec:11};
  const month=months[match[4]];
  if(month===undefined)return null;
  const localParts=new Intl.DateTimeFormat('en-CA',{
    timeZone:'Asia/Kolkata',year:'numeric'
  }).formatToParts(scheduledAt);
  const scheduledYear=Number(localParts.find(part=>part.type==='year')?.value);
  const years=match[5]?[Number(match[5])]:[scheduledYear-1,scheduledYear,scheduledYear+1];
  const candidates=years.map(year=>Date.parse(
    `${year}-${String(month+1).padStart(2,'0')}-${String(Number(match[3])).padStart(2,'0')}T${String(Number(match[1])).padStart(2,'0')}:${match[2]}:00+05:30`
  )).filter(Number.isFinite);
  if(!candidates.length)return null;
  const estimatedAt=candidates.sort((a,b)=>Math.abs(a-scheduledAt)-Math.abs(b-scheduledAt))[0];
  return {estimatedAt,updatedAt,delay:(estimatedAt-scheduledAt)/60000,
    platform:live.platform?String(live.platform):null,
    status:'running',arrived:Boolean(live.arrived),departed:Boolean(live.departed)};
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
  let delay=numeric(stop[`delay_in_${kind}`]);
  if(delay===null) {
    const actual=numeric(stop[`actual_${kind}_tm`]);
    if(actual!==null&&scheduled!==null)delay=(actual-scheduled)/60;
  }
  let updated=response.modified_at||response.lastUpdateIsoDate||'';
  if(/^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?$/.test(updated))updated+='+05:30';
  const timestamp=Date.parse(updated);
  return {status,stop,delay,updatedAt:Number.isFinite(timestamp)?timestamp:null,
    arrived:stop.arrived===true||stop.arrived===1,
    departed:stop.departed===true||stop.departed===1,
    platform:stop.platform?String(stop.platform):null};
}

export async function fetchMonitorSample(settings,first,second) {
  const times=journeyTimes(settings,first,second);
  if(!times)throw new Error('The selected timetable is incomplete.');
  const [incomingResult,outgoingResult,stationResult]=await Promise.allSettled([
    fetchLokoTrainStatus(first.no,times.firstDate),
    fetchLokoTrainStatus(second.no,times.secondDate),
    fetchLokoStationLive(settings.station,'',6)
  ]);
  let incoming=null,outgoing=null;
  const errors={};
  if(incomingResult.status==='fulfilled') {
    try {incoming=readRun(incomingResult.value,settings.station,'arrival',times.arrival)}
    catch(error) {errors.incoming=error.message}
  } else errors.incoming=incomingResult.reason?.message||'Live status unavailable.';
  if(outgoingResult.status==='fulfilled') {
    try {outgoing=readRun(outgoingResult.value,settings.station,'departure',times.departure)}
    catch(error) {errors.outgoing=error.message}
  } else errors.outgoing=outgoingResult.reason?.message||'Live status unavailable.';
  if(stationResult.status==='fulfilled') {
    const live=stationArrival(stationResult.value,first.no,times.arrival*60000);
    if(live&&(!incoming||incoming.updatedAt===null||live.updatedAt>incoming.updatedAt)) {
      incoming={...live,stop:null};
      delete errors.incoming;
    }
  }
  if(!incoming)throw new Error(errors.incoming||'Live arrival data is unavailable.');
  if(!outgoing)outgoing={status:'unknown',stop:null,delay:null,updatedAt:null,
    arrived:false,departed:false,platform:null};
  return {times,incoming,outgoing,errors};
}

export function evaluateSample(sample,settings,route,now,previous,isNewUpdate=true) {
  const {times,incoming,outgoing}=sample;
  const from=incoming.platform||settings.fromPf, to=outgoing.platform||settings.toPf;
  const matchesRoute=String(from)===String(settings.fromPf)&&String(to)===String(settings.toPf);
  const buffer=matchesRoute&&route?.mu_buf_min!=null&&route?.sigma_buf_min!=null?route:
    estimatedBuffer(from,to,settings.profile,settings.familiar);
  const confirmed=['running','end'].includes(incoming.status)&&incoming.delay!==null;
  const outgoingFresh=outgoing.updatedAt!=null&&now-outgoing.updatedAt<5*60000;
  const outgoingLive=['running','end'].includes(outgoing.status)||outgoing.departed;
  const departureDelay=outgoingLive&&outgoingFresh&&outgoing.delay!==null?outgoing.delay:0;
  const stale=incoming.updatedAt===null?null:Math.max(0,(now-incoming.updatedAt)/60000);
  // A timetable/ETA without a confirmed live delay remains explicitly an estimate.
  const delay=confirmed?incoming.delay:(previous?.last_confirmed_delay_min??0);
  const result=evaluateLivePoll({now_min:now/60000,sched_arr_1_min:times.arrival,
    sched_dep_2_min:times.departure+departureDelay,...buffer,delay_min:delay,
    stale_min:stale,is_confirmed_ping:confirmed&&isNewUpdate&&stale!==null&&stale<5,
    sensitivity:settings.sensitivity,prev_state:previous});
  const next=result.next_poll_min;
  return {...result,source:confirmed&&stale!==null?'Live estimate':'Scheduled / unverified estimate',
    errors:sample.errors||{},
    feed_stale:result.feed_stale||stale===null,platforms:[from,to],departure_delay_min:departureDelay,
    departure_estimate_stale:outgoingLive&&outgoing.delay!==null&&!outgoingFresh,
    journey:{
      arrival:{scheduledAt:times.arrival*60000,estimatedAt:confirmed?(times.arrival+delay)*60000:null,
        platform:incoming.platform,delay:confirmed?delay:null,updatedAt:incoming.updatedAt,
        status:incoming.status,arrived:incoming.arrived,departed:incoming.departed,
        stale:incoming.updatedAt==null||now-incoming.updatedAt>=5*60000},
      departure:{scheduledAt:times.departure*60000,
        estimatedAt:outgoingLive&&outgoing.delay!==null?(times.departure+outgoing.delay)*60000:null,
        platform:outgoing.platform,delay:outgoingLive?outgoing.delay:null,
        status:outgoing.status,arrived:outgoing.arrived,departed:outgoing.departed,
        updatedAt:outgoing.updatedAt,stale:!outgoingFresh}
    },
    platform_changed:from&&to&&(String(from)!==String(settings.fromPf)||String(to)!==String(settings.toPf)),
    next_poll_at:next&&now/60000<times.departure+departureDelay+5?new Date(now+next*60000).toISOString():null};
}
