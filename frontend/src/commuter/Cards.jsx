import React from 'react';
import {Activity, Accessibility, BriefcaseBusiness, Check, Clock3, Radio, TrainFront, UserRound, UsersRound, Watch, WifiOff} from 'lucide-react';
import {profiles} from './data';
const icons=[UserRound,BriefcaseBusiness,UsersRound,Accessibility];

export function JourneySummary({hub,first,second,date}) {
  return <section className="panel journey-strip">
    <div className="panel-icon"><TrainFront size={20}/></div>
    <div><small>LEG 1 · ARRIVAL</small><b>{first?.no} · {first?.name}</b><span>{first?.time} · PF {first?.pf}</span></div>
    <div className="summary-station"><small>TRANSFER</small><b>{hub.name}</b><span>{date}</span></div>
    <div><small>LEG 2 · DEPARTURE</small><b>{second?.no} · {second?.name}</b><span>{second?.time} · PF {second?.pf}</span></div>
  </section>;
}
export function StatusCard({trip,now,onSetup}) {
  const mins=trip?.next_poll_at?Math.max(0,Math.ceil((new Date(trip.next_poll_at).getTime()-now)/60000)):null;
  const pct=trip?.p_miss==null?null:Math.round(trip.p_miss*100);
  const state=trip?.alert_state;
  return <section className="panel status-panel">
    <div className="panel-head"><div className="panel-icon"><Radio size={20}/></div><div><h2>Live trip status</h2><p>Connection risk assessment</p></div></div>
    <div className="status-body">
      {state&&<div className={'state-pill '+state.toLowerCase()}><i/>{state.replace('_',' ')}</div>}
      <div className="risk-label">Miss probability <span>P_miss</span></div>
      <div className="risk-value">{pct??'—'}{pct!==null&&<small>%</small>}</div>
      <div className="risk-track"><div style={{width:(pct??0)+'%'}}/></div>
      <div className="risk-scale"><span>Low risk</span><span>High risk</span></div>
      <div className="metric-row"><div><Clock3 size={16}/> Spare margin</div><b>{trip?.margin_min==null?'—':(trip.margin_min>=0?'+':'')+trip.margin_min+' min'}</b></div>
      <div className="metric-row"><div><Activity size={16}/> Doubt range</div><b>{trip?.sigma_eff==null?'—':'± '+trip.sigma_eff+' min'}</b></div>
      {!!trip?.stale_min&&<div className="change-note"><WifiOff size={15}/> FEED_STALE · {trip.stale_min} min silent</div>}
      <div className="next-check"><Watch size={17}/> Next background check <b>{mins===null?'—':mins+' min'}</b></div>
      {!trip&&<button className="secondary alert-link" onClick={onSetup}>Save a journey to start monitoring</button>}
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
