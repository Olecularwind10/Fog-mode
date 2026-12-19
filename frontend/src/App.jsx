import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Activity, Bell, Snowflake, Route, Sun, Moon} from 'lucide-react';
import {createTrip, getTrip, isLive} from './api';
import {TripForm, AlertSettings} from './commuter/Forms';
import {StatusCard, ProfilePicker, JourneySummary} from './commuter/Cards';
import {stations} from './commuter/data';
import {istDate} from './replay/lokoApi';
import './style.css';
import './theme.css';

function App() {
  const [theme,setTheme]=useState(()=>{
    try {
      const saved=localStorage.getItem('fog-mode-theme');
      if (saved==='light' || saved==='dark') return saved;
    } catch {}
    return window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';
  });
  useEffect(()=>{
    document.documentElement.dataset.theme=theme;
    try {localStorage.setItem('fog-mode-theme',theme)} catch {}
  },[theme]);
  const [section,setSection]=useState('overview');
  const [settings,setSettings]=useState(()=>({
    station:'DR', first:'12124', second:'11007',
    date:istDate(), profile:'light', familiar:true,
    email:'', telegram:'', telegramOn:false, sensitivity:'balanced'
  }));
  const [trip,setTrip]=useState(null);
  const [remoteHub,setRemoteHub]=useState(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [now,setNow]=useState(Date.now());
  const hub=(remoteHub?.code===settings.station?remoteHub:null)||stations.find(s=>s.code===settings.station);
  const first=hub?.trains.find(t=>t.no===settings.first);
  const second=hub?.trains.find(t=>t.no===settings.second);
  const arrivalMinute=train=>{
    const time=train?.arr_time||train?.time;
    if(!time || !/^\d{1,2}:\d{2}$/.test(time))return null;
    const [hour,minute]=time.split(':').map(Number);
    return hour*60+minute;
  };
  const departureMinute=train=>{
    const time=train?.dep_time||train?.time;
    if(!time || !/^\d{1,2}:\d{2}$/.test(time))return null;
    const [hour,minute]=time.split(':').map(Number);
    return hour*60+minute;
  };
  const firstArrival=arrivalMinute(first);
  const secondDeparture=departureMinute(second);
  const transferGap=firstArrival===null||secondDeparture===null?null:
    (secondDeparture>firstArrival?secondDeparture-firstArrival:secondDeparture+1440-firstArrival);
  const valid=Boolean(first && second && first.no!==second.no && transferGap>=15 && transferGap<=720);
  const update=patch=>setSettings(s=>({...s,...patch}));
  const selectStation=station=>{
    setRemoteHub({...station,trains:[]});
    update({station:station.code,first:'',second:''});
  };
  const requestLiveSchedule=()=>{
    if(!hub)return;
    setRemoteHub(current=>current?.code===settings.station&&current.remote
      ?current
      :{code:settings.station,name:hub.name,remote:true,trains:[]});
  };
  const loadStationSchedule=station=>{
    setRemoteHub(station);
    const arrivals=station.trains.filter(train=>arrivalMinute(train)!==null);
    const departures=station.trains.filter(train=>departureMinute(train)!==null);
    const pair=arrivals.flatMap(arrival=>departures
      .filter(departure=>departure.no!==arrival.no)
      .map(departure=>({arrival,departure,arrive:arrivalMinute(arrival),depart:departureMinute(departure)})))
      .map(item=>({...item,gap:item.depart>item.arrive?item.depart-item.arrive:item.depart+1440-item.arrive}))
      .filter(item=>item.gap>=15 && item.gap<=240)
      .sort((a,b)=>a.arrive-b.arrive || a.gap-b.gap)[0];
    if(pair) update({first:pair.arrival.no,second:pair.departure.no});
  };
  const navigate=id=>{setSection(id);setError('');window.scrollTo(0,0)};

  useEffect(()=>{
    let active=true;
    setTrip(null);
    if (!isLive && valid) createTrip(settings,first,second).then(t=>{if(active)setTrip(t)});
    return()=>{active=false};
  },[settings]);
  useEffect(()=>{
    const timer=setInterval(()=>setNow(Date.now()),1000);
    return()=>clearInterval(timer);
  },[]);
  useEffect(()=>{
    if (!isLive || !trip?.trip_id) return;
    const timer=setInterval(()=>getTrip(trip.trip_id).then(setTrip).catch(e=>setError(e.message)),30000);
    return()=>clearInterval(timer);
  },[trip?.trip_id]);

  async function save(e) {
    e.preventDefault();
    if (!valid) {setError('Train 2 must depart 15 minutes to 12 hours after Train 1 at the same station.');return}
    setBusy(true);setError('');
    try {
      const result=await createTrip(settings,first,second);
      setTrip(result);setSection('overview');window.scrollTo(0,0);
    } catch(e) {setError(e.message)} finally {setBusy(false)}
  }
  const nav=[['overview',Activity,'Trip overview'],['setup',Route,'Journey setup'],['alerts',Bell,'Alert settings']];
  return <div className="app-shell min-h-screen">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><Snowflake size={25}/></div><div><strong>Fog Mode</strong><small>COMMUTER SYSTEM</small></div></div>
      <div className="side-label">WORKSPACE</div>
      <nav>{nav.map(([id,I,label])=><button key={id} className={'nav-item '+(section===id?'selected':'')} onClick={()=>navigate(id)}><I size={19}/>{label}</button>)}</nav>
      <div className="side-bottom"><Snowflake size={19}/><div><b>Winter operations</b><small>Fog readiness mode</small></div></div>
    </aside>
    <main>
      <header className="topbar">
        <div className="crumb">Commuter console <span>/</span> <b>{nav.find(n=>n[0]===section)[2]}</b></div>
        <div className="header-actions">
          <div className="mode"><i/>{isLive?'Live API':'Demo mode'}</div>
          <button className="theme-toggle" type="button" onClick={()=>setTheme(t=>t==='dark'?'light':'dark')}
            aria-label={theme==='dark'?'Switch to light mode':'Switch to dark mode'}
            title={theme==='dark'?'Switch to light mode':'Switch to dark mode'}>
            {theme==='dark'?<Sun size={18}/>:<Moon size={18}/>}
            <span>{theme==='dark'?'Light':'Dark'} mode</span>
          </button>
        </div>
      </header>
      <div className="content">
        {section==='overview' && <>
          <div className="page-heading"><div><div className="eyebrow">JOURNEY MONITOR</div><h1>Transfer overview</h1><p>Monitor your connection and manage your transfer preferences.</p></div><button className="secondary" onClick={()=>navigate('setup')}><Route size={16}/> Edit journey</button></div>
          <JourneySummary hub={hub} first={first} second={second} date={settings.date}/>
          <div className="overview-grid">
            <StatusCard trip={trip} now={now} onSetup={()=>navigate('setup')}/>
            <ProfilePicker settings={settings} update={update}/>
          </div>
          <button className="secondary alert-link" onClick={()=>navigate('alerts')}><Bell size={16}/> Alert settings</button>
        </>}
        {section==='setup' && <TripForm {...{settings,update,hub,first,second,valid,save,busy}}
          onStationSelect={selectStation} onScheduleLoaded={loadStationSchedule}
          onRequestLiveSchedule={requestLiveSchedule}/>}
        {section==='alerts' && <AlertSettings {...{settings,update,valid,save,busy}}/>}
        {error && <div className="error" role="alert">{error}</div>}
        <footer>Fog Mode · Commuter workspace</footer>
      </div>
    </main>
    <nav className="mobile-nav">{nav.map(([id,I,label])=><button key={id} className={section===id?'active':''} onClick={()=>navigate(id)}><I size={19}/>{label}</button>)}</nav>
  </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
