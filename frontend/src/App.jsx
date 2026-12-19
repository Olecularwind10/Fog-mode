import React, {lazy, Suspense, useEffect, useMemo, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Activity, Bell, Snowflake, Route, Sun, Moon, FlaskConical} from 'lucide-react';
import {createTrip, getTrip, getMap, isLive} from './api';
import {TripForm, AlertSettings} from './commuter/Forms';
import {StatusCard, ProfilePicker, JourneySummary} from './commuter/Cards';
import {stations, stationSettings} from './commuter/data';
import {previewRoute, previewRisk} from './commuter/route';
import {useLokoMonitor} from './commuter/useLokoMonitor';
import {readJourney, writeJourney} from './commuter/journeyStorage';
import {StationMap} from './commuter/StationMap';
import {istDate} from './replay/lokoApi';
import './style.css';
import './theme.css';
import './station-map.css';

const ReplayLabPage=lazy(()=>import('./replay/ReplayLabPage').then(m=>({default:m.ReplayLabPage})));
const arrivalMinute=train=>minutes(train?.arr_time||train?.time);
const departureMinute=train=>minutes(train?.dep_time||train?.time);
function minutes(time) {
  if (!time || !/^\d{1,2}:\d{2}$/.test(time)) return null;
  const [hour,minute]=time.split(':').map(Number);
  return hour*60+minute;
}

function App() {
  const [theme,setTheme]=useState(()=>{
    try {
      const saved=localStorage.getItem('fog-mode-theme');
      if (saved==='light'||saved==='dark') return saved;
    } catch {}
    return window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';
  });
  useEffect(()=>{
    document.documentElement.dataset.theme=theme;
    try {localStorage.setItem('fog-mode-theme',theme)} catch {}
  },[theme]);
  const [section,setSection]=useState('overview');
  const [savedJourney]=useState(()=>{try{return readJourney(window.localStorage)}catch{return null}});
  const [settings,setSettings]=useState(()=>({
    ...stationSettings('DR'), fromPosition:'middle',toPosition:'middle',
    date:istDate(),profile:'light',familiar:true,email:'',telegram:'',
    telegramOn:false,sensitivity:'balanced',...savedJourney?.settings
  }));
  const [remoteHub,setRemoteHub]=useState(()=>savedJourney?.remoteHub||null);
  const [trip,setTrip]=useState(null);
  const [liveMap,setLiveMap]=useState(null);
  const [mapError,setMapError]=useState('');
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [now,setNow]=useState(Date.now());
  const catalog=stations.find(s=>s.code===settings.station);
  const hub=useMemo(()=>remoteHub?.code===settings.station
    ? {...catalog,...remoteHub,graph:catalog?.graph} : catalog,
    [catalog,remoteHub,settings.station]);
  const first=hub?.trains.find(t=>t.no===settings.first);
  const second=hub?.trains.find(t=>t.no===settings.second);
  const arrive=arrivalMinute(first), depart=departureMinute(second);
  const gap=arrive===null||depart===null?null:(depart>arrive?depart-arrive:depart+1440-arrive);
  const valid=Boolean(first&&second&&first.no!==second.no&&gap>=15&&gap<=720);
  const update=patch=>setSettings(s=>({...s,...patch}));
  const navigate=id=>{setSection(id);setError('');window.scrollTo(0,0)};

  const localMap=useMemo(()=>hub?.graph?previewRoute(hub.graph,settings):null,[hub?.graph,settings]);
  const route=liveMap??localMap;
  const demoTrip=useMemo(()=>valid?previewRisk(localMap,settings,first,second):null,[localMap,settings,first,second,valid]);
  const lokoEnabled=Boolean(section==='overview'&&hub?.remote&&valid);
  const loko=useLokoMonitor(lokoEnabled,settings,first,second,localMap);
  useEffect(()=>{
    if(section==='overview'&&valid&&hub) {
      try {writeJourney(window.localStorage,settings,hub)} catch {}
    }
  },[section,valid,hub,settings]);

  const selectStation=station=>{
    if (!station.remote && stations.some(s=>s.code===station.code)) {
      setRemoteHub(null);update(stationSettings(station.code));
    } else {
      setRemoteHub({...station,trains:[]});
      update({station:station.code,first:'',second:'',fromPf:'',toPf:''});
    }
  };
  const requestLiveSchedule=()=>{
    if (hub) setRemoteHub(current=>current?.code===settings.station&&current.remote
      ?current:{code:settings.station,name:hub.name,remote:true,trains:[]});
  };
  const loadStationSchedule=station=>{
    const selected=[first,second].filter(Boolean);
    const missing=hub?.remote&&hub.code===station.code?selected.filter(t=>!station.trains.some(n=>n.no===t.no)):[];
    setRemoteHub(missing.length?{...station,trains:[...station.trains,...missing]}:station);
    // Reopening setup must preserve the selected services when they still exist.
    if(missing.length||station.trains.some(t=>t.no===settings.first)&&station.trains.some(t=>t.no===settings.second))return;
    const arrivals=station.trains.filter(t=>arrivalMinute(t)!==null);
    const departures=station.trains.filter(t=>departureMinute(t)!==null);
    const pair=arrivals.flatMap(a=>departures.filter(b=>b.no!==a.no)
      .map(b=>({a,b,arrive:arrivalMinute(a),depart:departureMinute(b)})))
      .map(p=>({...p,gap:p.depart>p.arrive?p.depart-p.arrive:p.depart+1440-p.arrive}))
      .filter(p=>p.gap>=15&&p.gap<=240)
      .sort((a,b)=>a.arrive-b.arrive||a.gap-b.gap)[0];
    if(pair) update({first:pair.a.no,second:pair.b.no});
  };
  useEffect(()=>{
    const platforms=hub?.graph?.platforms;
    const choose=(train,defaultPf)=>{
      const pf=String(train?.pf??'');
      return platforms?(platforms.includes(pf)?pf:(train?defaultPf:'')):(pf==='—'?'':pf);
    };
    setSettings(s=>({...s,fromPf:choose(first,hub?.graph?.default_from_pf??''),
      toPf:choose(second,hub?.graph?.default_to_pf??'')}));
  },[settings.station,first?.no,first?.pf,second?.no,second?.pf,hub?.graph]);
  useEffect(()=>{setTrip(null)},[settings]);
  useEffect(()=>{
    let active=true;
    setLiveMap(null);setMapError('');
    if (isLive&&hub?.graph&&settings.fromPf&&settings.toPf) getMap(settings).then(result=>{
      if(!active)return;
      if(result.from_position!==settings.fromPosition||result.to_position!==settings.toPosition)
        setMapError('The API does not confirm coach-position routing. Showing the local estimate.');
      else setLiveMap(result);
    }).catch(()=>{if(active)setMapError('Station API unavailable. Showing the local estimate.')});
    return()=>{active=false};
  },[isLive,hub?.graph,settings.station,settings.fromPf,settings.toPf,settings.fromPosition,settings.toPosition,settings.profile,settings.familiar]);
  useEffect(()=>{
    const timer=setInterval(()=>setNow(Date.now()),1000);
    return()=>clearInterval(timer);
  },[]);
  useEffect(()=>{
    if(!isLive||!trip?.trip_id)return;
    const timer=setInterval(()=>getTrip(trip.trip_id).then(setTrip).catch(e=>setError(e.message)),30000);
    return()=>clearInterval(timer);
  },[trip?.trip_id]);
  async function save(e) {
    e.preventDefault();
    if(!valid){setError('Train 2 must depart 15 minutes to 12 hours after Train 1 at the same station.');return}
    setBusy(true);setError('');
    try {
      // Loko runs are evaluated in this browser. The AWS trip service may only
      // know its own seeded trains and cannot resolve arbitrary Loko runs.
      const result=hub?.remote?null:await createTrip(settings,first,second);
      setTrip(result);setSection('overview');window.scrollTo(0,0);
    } catch(e){setError(e.message)} finally{setBusy(false)}
  }
  const nav=[['overview',Activity,'Trip overview'],['setup',Route,'Journey setup'],
    ['alerts',Bell,'Alert settings'],['replay',FlaskConical,'Replay Lab']];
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
        <div className="header-actions"><div className="mode"><i/>{hub?.remote?'Live monitoring':isLive?'Live API':'Demo mode'}</div>
          <button className="theme-toggle" type="button" onClick={()=>setTheme(t=>t==='dark'?'light':'dark')}
            aria-label={theme==='dark'?'Switch to light mode':'Switch to dark mode'}>
            {theme==='dark'?<Sun size={18}/>:<Moon size={18}/>}<span>{theme==='dark'?'Light':'Dark'} mode</span>
          </button>
        </div>
      </header>
      <div className="content">
        {section==='overview'&&<>
          <div className="page-heading"><div><div className="eyebrow">JOURNEY MONITOR</div><h1>Transfer overview</h1><p>Monitor your connection and manage your transfer preferences.</p></div><button className="secondary" onClick={()=>navigate('setup')}><Route size={16}/> Edit journey</button></div>
          {hub&&<JourneySummary hub={hub} first={first} second={second} date={settings.date} liveJourney={lokoEnabled?loko.trip?.journey:null} unavailable={lokoEnabled&&Boolean(loko.error)}/>}
          <div className="overview-grid"><StatusCard trip={lokoEnabled?loko.trip:isLive?trip:demoTrip} now={now}
            monitor={lokoEnabled?loko:null} onSetup={()=>navigate('setup')}/><ProfilePicker settings={settings} update={update}/></div>
          {hub?.graph?<StationMap graph={hub.graph} route={route} settings={settings} update={update} error={mapError}/>
            :<p className="form-note">No schematic is available for this station.</p>}
          <button className="secondary alert-link" onClick={()=>navigate('alerts')}><Bell size={16}/> Alert settings</button>
        </>}
        {section==='setup'&&<TripForm {...{settings,update,hub,first,second,valid,save,busy}}
          onStationSelect={selectStation} onScheduleLoaded={loadStationSchedule} onRequestLiveSchedule={requestLiveSchedule}/>}
        {section==='alerts'&&<AlertSettings {...{settings,update,valid,save,busy}}/>}
        {section==='replay'&&<Suspense fallback={<p>Loading Replay Lab…</p>}><ReplayLabPage/></Suspense>}
        {error&&<div className="error" role="alert">{error}</div>}
        <footer>Fog Mode · Commuter workspace</footer>
      </div>
    </main>
    <nav className="mobile-nav">{nav.map(([id,I,label])=><button key={id} className={section===id?'active':''} onClick={()=>navigate(id)}><I size={19}/>{label}</button>)}</nav>
  </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
