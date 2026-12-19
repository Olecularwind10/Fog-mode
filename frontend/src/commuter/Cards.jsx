import React from 'react';
import {Activity, Accessibility, BriefcaseBusiness, Check, Clock3, Radio, TrainFront, UserRound, UsersRound, Watch, WifiOff} from 'lucide-react';
import {profiles} from './data';
const icons=[UserRound,BriefcaseBusiness,UsersRound,Accessibility];

function liveClock(timestamp) {
  return new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(timestamp);
}
function liveDate(timestamp) {
  return new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(timestamp);
}
function LegTime({live,time,pf,unavailable}) {
  const platform=live?.platform||pf||'—';
  if(!live)return <span>{time||'—'} · PF {platform}</span>;
  const estimated=live.estimatedAt!==null;
  const dayChanged=estimated&&liveDate(live.estimatedAt)!==liveDate(live.scheduledAt);
  return <span>{estimated?(live.stale||unavailable?'Last est. ':'Est. ')+liveClock(live.estimatedAt)+(dayChanged?' · '+liveDate(live.estimatedAt):''):liveClock(live.scheduledAt)} · PF {platform}
    {estimated&&<small className="leg-schedule">Scheduled {liveClock(live.scheduledAt)} · {live.delay>0?'+':''}{live.delay} min</small>}
  </span>;
}

export function JourneySummary({hub,first,second,date,liveJourney,unavailable}) {
  return <section className="panel journey-strip">
    <div className="panel-icon"><TrainFront size={20}/></div>
    <div><small>LEG 1 · ARRIVAL</small><b>{first?.no} · {first?.name}</b><LegTime live={liveJourney?.arrival} time={first?.arr_time||first?.time} pf={first?.pf} unavailable={unavailable}/></div>
    <div className="summary-station"><small>TRANSFER</small><b>{hub.name}</b><span>{date}</span></div>
    <div><small>LEG 2 · DEPARTURE</small><b>{second?.no} · {second?.name}</b><LegTime live={liveJourney?.departure} time={second?.dep_time||second?.time} pf={second?.pf} unavailable={unavailable}/></div>
  </section>;
}
export function StatusCard({trip,now,onSetup,monitor}) {
  const mins=trip?.next_poll_at?Math.max(0,Math.ceil((new Date(trip.next_poll_at).getTime()-now)/60000)):null;
  const pct=trip?.p_miss==null?null:Math.round(trip.p_miss*100);
  const state=trip?.alert_state;
  return <section className="panel status-panel">
    <div className="panel-head"><div className="panel-icon"><Radio size={20}/></div><div><h2>Live trip status</h2><p>Connection risk assessment</p></div></div>
    <div className="status-body">
      {monitor&&<div className="form-note" role="status">{monitor.loading?'Checking live train status…':
        monitor.error?'Live status unavailable · '+monitor.error:trip?.source||'Waiting for live status'}</div>}
      {monitor?.error&&trip&&<small>Showing the last successful estimate.</small>}
      {monitor&&trip?.journey?.arrival?.updatedAt!=null&&<small>Incoming feed updated {liveDate(trip.journey.arrival.updatedAt)} {liveClock(trip.journey.arrival.updatedAt)} IST</small>}
      {state&&<div className={'state-pill '+state.toLowerCase()}><i/>{state.replace('_',' ')}</div>}
      <div className="risk-label">Miss probability <span>P_miss</span></div>
      <div className="risk-value">{pct??'—'}{pct!==null&&<small>%</small>}</div>
      <div className="risk-track"><div style={{width:(pct??0)+'%'}}/></div>
      <div className="risk-scale"><span>Low risk</span><span>High risk</span></div>
      <div className="metric-row"><div><Clock3 size={16}/> Spare margin</div><b>{trip?.margin_min==null?'—':(trip.margin_min>=0?'+':'')+trip.margin_min+' min'}</b></div>
      <div className="metric-row"><div><Activity size={16}/> Doubt range</div><b>{trip?.sigma_eff==null?'—':'± '+trip.sigma_eff+' min'}</b></div>
      {(trip?.feed_stale||(!monitor&&!!trip?.stale_min))&&<div className="change-note"><WifiOff size={15}/> FEED_STALE · {trip.stale_min==null?'update time unknown':trip.stale_min+' min silent'}</div>}
      {trip?.platform_changed&&<div className="change-note">Live platforms · PF {trip.platforms[0]} → PF {trip.platforms[1]}</div>}
      {!!trip?.departure_delay_min&&<div className="change-note">Train 2 estimated departure · {trip.departure_delay_min>0?'+':''}{trip.departure_delay_min} min</div>}
      {trip?.departure_estimate_stale&&<div className="change-note">Train 2 estimate is stale. Risk uses its scheduled departure.</div>}
      <div className="next-check"><Watch size={17}/> {monitor?'Suggested next check':'Next background check'} <b>{mins===null?'—':mins+' min'}</b></div>
      {monitor&&<button className="secondary alert-link" disabled={monitor.loading} onClick={monitor.refresh}>Refresh live status</button>}
      {monitor&&<small>{monitor.automatic?'Automatic live checks are enabled.':'Live status checks on opening or returning to this tab. Use refresh for another check.'} Results may be cached for one minute.</small>}
      {!trip&&!monitor&&<button className="secondary alert-link" onClick={onSetup}>Save a journey to start monitoring</button>}
    </div>
  </section>;
}
export function ProfilePicker({settings,update}) {
  return <section className="panel profile-panel">
    <div className="panel-head"><div className="panel-icon"><Accessibility size={20}/></div><div><h2>Transfer profile</h2><p>Set your mobility needs for the journey.</p></div></div>
    <div className="chips">{profiles.map((p,i)=>{const I=icons[i];return <button key={p.id} aria-pressed={settings.profile===p.id} className={'chip '+(settings.profile===p.id?'active':'')} onClick={()=>update({profile:p.id})}><I size={17}/>{p.label}{settings.profile===p.id&&<Check size={15}/>}</button>})}</div>
    <div className="familiar"><span>Station familiarity</span><div className="seg">{[true,false].map(v=><button key={String(v)} aria-pressed={settings.familiar===v} className={settings.familiar===v?'active':''} onClick={()=>update({familiar:v})}>{v?'Familiar':'First time'}</button>)}</div></div>
  </section>;
}
