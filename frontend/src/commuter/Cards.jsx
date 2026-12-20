import React from 'react';
import {Accessibility, ArrowUpRight, Clock3, RefreshCw, Route, TrainFront, UserRound, BriefcaseBusiness, UsersRound, Check} from 'lucide-react';
import {profiles} from './data';

const icons=[UserRound,BriefcaseBusiness,UsersRound,Accessibility];

function liveClock(timestamp) {
  return Number.isFinite(timestamp)?new Intl.DateTimeFormat('en-GB',{
    timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',hourCycle:'h23'
  }).format(timestamp):'—';
}

function freshnessLabel(trip,monitor,sampleMode) {
  if(sampleMode)return 'Live feed not connected';
  if(trip?.scheduledOnly||trip?.source?.toLowerCase().includes('scheduled')) return monitor?.error
    ? 'Live feed unavailable · scheduled estimate'
    : monitor?.loading?'Scheduled estimate · checking live feed':'Scheduled estimate · no live report';
  if(monitor?.loading&&!trip)return 'Checking Loko…';
  if(monitor?.error)return 'Status needs attention';
  if(!trip)return 'No live report yet';
  if(trip.feed_stale)return 'Feed is stale';
  return 'Fresh report';
}

function TileTag({children}) {
  return <span className="data-chip">{children}</span>;
}

export function RiskTile({trip,sourceLabel,sampleMode,monitor}) {
  const probability=Number.isFinite(trip?.p_miss)?Math.round(trip.p_miss*100):null;
  const state=trip?.alert_state?.replaceAll('_',' ')||'WAITING FOR DATA';
  const margin=Number.isFinite(trip?.margin_min)?trip.margin_min:null;
  const doubt=Number.isFinite(trip?.sigma_eff)?trip.sigma_eff:null;
  return <section className="bento-tile risk-tile w2 h2" data-slot="f" data-bento-tile>
    <div className="tile-head">
      <div><p className="tile-title">Connection risk</p><p className="tile-sub">Probability of missing Train 2</p></div>
      <TileTag>{sourceLabel}</TileTag>
    </div>
    <div className="risk-hero">
      <div className="big risk-number">{probability===null?'—':probability}<span>{probability===null?'':'%'}</span></div>
      <div className="risk-state">{state}</div>
    </div>
    <div className="risk-track" role="meter" aria-label="Miss probability"
      aria-valuenow={probability??0} aria-valuemin="0" aria-valuemax="100">
      <span style={{width:`${probability??0}%`}}/>
    </div>
    <div className="tile-sub risk-scale"><span>Lower risk</span><span>Higher risk</span></div>
    <div className="risk-support">
      <div><span>Spare margin</span><b>{margin===null?'—':`${margin>=0?'+':''}${margin} min`}</b></div>
      <div><span>Doubt range</span><b>{doubt===null?'—':`± ${doubt} min`}</b></div>
    </div>
    <div className="risk-foot">
      <span>{trip?.feed_stale?'FEED_STALE':trip?.source||freshnessLabel(trip,monitor,sampleMode)}</span>
      {monitor&&<button className="icon-pill" type="button" onClick={monitor.refresh} disabled={monitor.loading}
        aria-label="Refresh live status"><RefreshCw size={16}/></button>}
    </div>
  </section>;
}

export function JourneyLegTile({leg,train,live,station,sampleMode}) {
  const first=leg==='arrival';
  const actual=first?live?.arrived:live?.departed;
  const hasEstimate=Number.isFinite(live?.estimatedAt);
  const time=hasEstimate?liveClock(live.estimatedAt):train?.arr_time||train?.dep_time||train?.time||'—';
  const timeLabel=actual?'ACTUAL':hasEstimate?(live.stale?'LAST ESTIMATE':'LIVE ESTIMATE'):'SCHEDULED';
  let status='';
  if(live?.departed)status=`Departed from ${station}`;
  else if(live?.arrived)status=`Arrived at ${station}`;
  else if(live?.status==='running')status=first?'Running':'Running · yet to depart';
  else if(live?.status==='not_started')status='Not started';
  else if(live?.status==='end')status='Service completed';
  const updated=live?.updatedAt?`${live.stale?'Last report':'Updated'} ${liveClock(live.updatedAt)} IST`:'';
  return <article className={`bento-tile leg-tile ${first?'arrival-tile':'departure-tile'}`} data-slot={first?'b':'d'} data-bento-tile>
    <div className="tile-head">
      <p className="tile-title">Train {first?'1 · arrival':'2 · departure'}</p>
      <TileTag>{sampleMode?'SAMPLE DATA':hasEstimate?'LIVE':'TIMETABLE'}</TileTag>
    </div>
    <div className="train-identity"><TrainFront size={17}/><span>{train?.no||'—'} · {train?.name||'Select train'}</span></div>
    <div className="tile-time-label">{timeLabel}</div>
    <div className="big leg-time">{time}</div>
    <div className="tile-sub">{live?.platform||train?.pf?`Platform ${live?.platform||train?.pf}`:'Platform unavailable'}</div>
    {hasEstimate&&<div className="leg-schedule">Scheduled {first?train?.arr_time||train?.time||'—':train?.dep_time||train?.time||'—'} · {live.delay>0?'+':''}{live.delay??0} min</div>}
    {status&&<div className="leg-status">{status}{updated?` · ${updated}`:''}</div>}
  </article>;
}

export function MetricTile({title,value,unit='',caption,slot='n',className='',sampleMode}) {
  return <article className={`bento-tile metric-tile ${className}`} data-slot={slot} data-bento-tile>
    <div className="tile-head"><p className="tile-title">{title}</p>{sampleMode&&<TileTag>SAMPLE DATA</TileTag>}</div>
    <div className="big metric-number">{value}<span>{unit}</span></div>
    <p className="tile-sub">{caption}</p>
  </article>;
}

export function ConnectionTile({minutes,live,sampleMode}) {
  const value=Number.isFinite(minutes)?Math.round(minutes):null;
  return <article className="bento-tile metric-tile" data-slot="a" data-bento-tile>
    <div className="tile-head"><p className="tile-title">Transfer window</p>{sampleMode&&<TileTag>SAMPLE DATA</TileTag>}</div>
    <div className="big metric-number">{value??'—'}<span>{value===null?'':' min'}</span></div>
    <p className="tile-sub">{sampleMode?'Sample schedules':live?'Based on live estimates':'Based on timetable'}</p>
  </article>;
}

export function FeedTile({trip,monitor,sampleMode}) {
  const live=trip?.journey?.arrival;
  const scheduledOnly=trip?.scheduledOnly||trip?.source?.toLowerCase().includes('scheduled');
  const value=sampleMode||scheduledOnly?'—':Number.isFinite(trip?.stale_min)?`${trip.stale_min}`:'—';
  const caption=sampleMode?freshnessLabel(trip,monitor,true):freshnessLabel(trip,monitor,false);
  return <article className="bento-tile metric-tile feed-tile" data-slot="n" data-bento-tile>
    <div className="tile-head"><p className="tile-title">Feed freshness</p>
      {trip?.feed_stale&&<TileTag>FEED_STALE</TileTag>}</div>
    <div className="big metric-number">{value}<span>{value==='—'?'':' min'}</span></div>
    <p className="tile-sub">{caption}</p>
    {live?.updatedAt&&<p className="tile-sub">Last update {liveClock(live.updatedAt)} IST</p>}
  </article>;
}

export function JourneyActionTile({onSetup,onAlerts}) {
  return <article className="bento-tile action-tile" data-slot="b" data-bento-tile>
    <p className="tile-title">Your journey</p>
    <p className="action-title">Make a better connection.</p>
    <div className="action-buttons">
      <button className="round-arrow" type="button" onClick={onSetup} aria-label="Edit journey"><ArrowUpRight size={20}/></button>
      <button className="text-pill" type="button" onClick={onAlerts}>Alert settings</button>
    </div>
  </article>;
}

export function ProfilePicker({settings,update}) {
  return <section className="bento-tile profile-tile w2" data-slot="k" data-bento-tile>
    <div className="tile-head"><div><p className="tile-title">Transfer profile</p><p className="tile-sub">Walking pace and station familiarity adjust the buffer.</p></div><Accessibility size={20}/></div>
    <div className="profile-options">{profiles.map((profile,index)=>{
      const Icon=icons[index];
      return <button key={profile.id} type="button" aria-pressed={settings.profile===profile.id}
        className={`profile-option ${settings.profile===profile.id?'active':''}`}
        onClick={()=>update({profile:profile.id})}><Icon size={16}/><span>{profile.label}</span>
        {settings.profile===profile.id&&<Check size={14}/>}</button>;
    })}</div>
    <div className="familiar-toggle"><span>Station familiarity</span>
      {[true,false].map(value=><button key={String(value)} type="button" aria-pressed={settings.familiar===value}
        className={settings.familiar===value?'active':''} onClick={()=>update({familiar:value})}>
        {value?'Familiar':'First time'}</button>)}
    </div>
  </section>;
}
