import React from 'react';
import {ArrowRight, Bell, Route} from 'lucide-react';
import {stations} from './data';

export function TripForm({settings:s,update,hub,first,second,valid,save,busy}) {
  return <>
    <div className="page-heading"><div><div className="eyebrow">JOURNEY SETUP</div><h1>Plan your transfer</h1><p>Choose two services at the same junction.</p></div></div>
    <form className="panel form-panel" onSubmit={save}>
      <div className="panel-head"><div className="panel-icon"><Route size={20}/></div><div><h2>Two-leg journey</h2><p>Scheduled times follow your selected services.</p></div></div>
      <div className="fields">
        <label>Transfer station<select value={s.station} onChange={e=>update({station:e.target.value,first:'12124',second:'11007'})}>{stations.map(st=><option key={st.code} value={st.code}>{st.name} ({st.code})</option>)}</select></label>
        <label>Journey date<input required type="date" value={s.date} onChange={e=>update({date:e.target.value})}/></label>
        {['first','second'].map((key,i)=><label key={key}>Train {i+1} · {i?'departure':'arrival'}<select value={s[key]} onChange={e=>update({[key]:e.target.value})}>{hub.trains.map(t=><option key={t.no} value={t.no}>{t.no} · {t.name} · {t.time}</option>)}</select></label>)}
      </div>
      <div className="form-note">Arrival {first?.time} · PF {first?.pf} &nbsp; → &nbsp; Departure {second?.time} · PF {second?.pf}</div>
      {!valid&&<div className="error">Train 2 must depart after Train 1.</div>}
      <button className="primary" disabled={busy||!valid}>Save journey <ArrowRight size={16}/></button>
    </form>
  </>;
}
export function AlertSettings({settings:s,update,valid,save,busy}) {
  return <>
    <div className="page-heading"><div><div className="eyebrow">NOTIFICATIONS</div><h1>Alert settings</h1><p>Choose your notification channels and sensitivity.</p></div></div>
    <form className="panel form-panel" onSubmit={save}>
      <div className="panel-head"><div className="panel-icon"><Bell size={20}/></div><div><h2>Alert preferences</h2><p>Configure how you receive connection warnings.</p></div></div>
      <div className="fields">
        <label>Email address<input type="email" required placeholder="you@example.com" value={s.email} onChange={e=>update({email:e.target.value})}/></label>
        <label className="checkbox-label"><input type="checkbox" checked={s.telegramOn} onChange={e=>update({telegramOn:e.target.checked})}/> Enable Telegram</label>
        {s.telegramOn&&<label>Telegram chat ID<input required value={s.telegram} onChange={e=>update({telegram:e.target.value})}/></label>}
      </div>
      <div className="familiar"><span>Sensitivity</span><div className="seg">{['balanced','cautious'].map(v=><button type="button" key={v} className={s.sensitivity===v?'active':''} onClick={()=>update({sensitivity:v})}>{v[0].toUpperCase()+v.slice(1)}</button>)}</div></div>
      <button className="primary" disabled={busy||!valid}>Save preferences <ArrowRight size={16}/></button>
    </form>
  </>;
}
