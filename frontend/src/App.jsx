import React, {lazy, Suspense, useEffect, useLayoutEffect, useMemo, useRef, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Activity, Bell, FlaskConical, Moon, Route, Sun, TrainFront} from 'lucide-react';
import {createTrip, getTrip, getMap, isLive} from './api';
import {TripForm, AlertSettings} from './commuter/Forms';
import {BentoDashboard} from './commuter/BentoDashboard';
import {stations, stationSettings} from './commuter/data';
import {estimatedBuffer} from './commuter/liveDecision';
import {previewRoute, previewRisk, previewScheduledRisk} from './commuter/route';
import {useLokoMonitor} from './commuter/useLokoMonitor';
import {readJourney, writeJourney} from './commuter/journeyStorage';
import {istDate} from './replay/lokoApi';
import {applyBentoTheme, palettes, persistBentoTheme, readBentoTheme} from './bentoTheme';
import {useBentoMotion} from './useBentoMotion';
import './style.css';
import './theme.css';
import './station-map.css';
import './bento.css';

const ReplayLabPage=lazy(()=>import('./replay/ReplayLabPage').then(m=>({default:m.ReplayLabPage})));
const arrivalMinute=train=>minutes(train?.arr_time||train?.time);
const departureMinute=train=>minutes(train?.dep_time||train?.time);
function minutes(time) {
  if (!time || !/^\d{1,2}:\d{2}$/.test(time)) return null;
  const [hour,minute]=time.split(':').map(Number);
  return hour*60+minute;
}

function App() {
  const [theme,setTheme]=useState(readBentoTheme);
  const [motionKey,setMotionKey]=useState(0);
  const contentRef=useRef(null);
  useLayoutEffect(()=>{
    applyBentoTheme(theme);
    persistBentoTheme(theme);
  },[theme]);
  useBentoMotion(contentRef,`${motionKey}:${theme.palette}:${theme.mode}`);
  const [section,setSection]=useState('overview');
  const [savedJourney]=useState(()=>{try{return readJourney(window.localStorage)}catch{return null}});
  const [settings,setSettings]=useState(()=>({
    ...stationSettings('DR'), fromPosition:'middle',toPosition:'middle',
    profile:'light',familiar:true,email:'',telegram:'',telegramOn:false,sensitivity:'balanced',
    ...savedJourney?.settings,date:istDate()
  }));
  const [remoteHub,setRemoteHub]=useState(()=>savedJourney?.remoteHub||null);
  const [trip,setTrip]=useState(null);
  const [liveMap,setLiveMap]=useState(null);
  const [mapError,setMapError]=useState('');
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const catalog=stations.find(s=>s.code===settings.station);
  const hub=useMemo(()=>remoteHub?.code===settings.station
    ? {...catalog,...remoteHub,graph:catalog?.graph} : catalog,
    [catalog,remoteHub,settings.station]);
  const first=hub?.trains.find(t=>t.no===settings.first);
  const second=hub?.trains.find(t=>t.no===settings.second);
  const arrive=arrivalMinute(first), depart=departureMinute(second);
  const gap=arrive===null||depart===null?null:(depart>arrive?depart-arrive:depart+1440-arrive);
  const selected=Boolean(first&&second&&first.no!==second.no);
  const update=patch=>setSettings(s=>({...s,...patch}));
  const navigate=id=>{setSection(id);setError('');window.scrollTo(0,0)};

  const localMap=useMemo(()=>hub?.graph?previewRoute(hub.graph,settings):null,[hub?.graph,settings]);
  const route=liveMap??localMap;
  const lokoEnabled=Boolean((section==='overview'||section==='setup')&&hub?.remote&&selected);
  const loko=useLokoMonitor(lokoEnabled,settings,first,second,localMap);
  const liveArrival=loko.trip?.journey?.arrival?.estimatedAt;
  const liveDeparture=loko.trip?.journey?.departure?.estimatedAt;
  const departureDeparted=Boolean(loko.trip?.journey?.departure?.departed);
  const liveGap=Number.isFinite(liveArrival)&&Number.isFinite(liveDeparture)
    ?(liveDeparture-liveArrival)/60000:null;
  const activeGap=liveGap??gap;
  const valid=Boolean(selected&&activeGap>=15&&activeGap<=720);
  const demoTrip=useMemo(()=>valid?previewRisk(localMap,settings,first,second):null,[localMap,settings,first,second,valid]);
  const scheduledFallback=useMemo(()=>{
    if(!hub?.remote||!valid||loko.trip)return null;
    const buffer=localMap||estimatedBuffer(settings.fromPf,settings.toPf,settings.profile,settings.familiar);
    return previewScheduledRisk(buffer,settings,first,second);
  },[hub?.remote,valid,loko.trip,localMap,settings,first,second]);
  const dashboardTrip=hub?.remote?loko.trip||scheduledFallback:trip||demoTrip;
  const scheduledOnlyProbability=dashboardTrip?.scheduledOnly||
    dashboardTrip?.source?.toLowerCase().includes('scheduled');
  const connectionMode=hub?.remote
    ?{label:scheduledOnlyProbability?'Scheduled estimate':loko.trip?.feed_stale?'Loko stale':
      loko.trip?'Loko live':loko.loading?'Checking Loko':'Loko unavailable',
    state:scheduledOnlyProbability?'sample':loko.trip?.feed_stale?'sample':
      loko.trip?'live':loko.loading?'api':'sample'}
    :{label:isLive?'API connected':'Sample data',state:isLive?'api':'sample'};
  const sampleMode=!hub?.remote&&!trip;
  const sourceLabel=hub?.remote?'LOKO LIVE':trip?'AWS API':'SAMPLE DATA';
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
    ['alerts',Bell,'Alert settings'],['replay',FlaskConical,'Replay']];
  return <div className="app-shell min-h-screen">
    <header className="bento-topbar">
      <div className="brand-lockup"><div className="brand-mark"><TrainFront size={21}/></div>
        <div><strong>Fog Mode</strong><small>COMMUTER INTELLIGENCE</small></div>
        <p>Make every transfer count.</p>
      </div>
      <div className="topbar-tools">
        <div className="palette-control" aria-label="Color palette">
          <div className="palette-swatches">{palettes.map((palette,index)=><button key={palette.id} type="button"
            className={theme.palette===palette.id?'active':''} aria-label={`${palette.name} palette`}
            aria-pressed={theme.palette===palette.id}
            style={{'--swatch-a':palette.a,'--swatch-b':palette.b,'--swatch-d':palette.d}}
            onClick={()=>setTheme(current=>({...current,palette:palette.id}))}/>)}</div>
          <span>{palettes.find(palette=>palette.id===theme.palette)?.name}</span>
        </div>
        <button className="theme-toggle" type="button" onClick={()=>setTheme(current=>({...current,mode:current.mode==='dark'?'light':'dark'}))}
          aria-label={theme.mode==='dark'?'Switch to light mode':'Switch to dark mode'}>
          {theme.mode==='dark'?<Sun size={17}/>:<Moon size={17}/>}<span>{theme.mode==='dark'?'Light':'Dark'}</span>
        </button>
      </div>
    </header>
    <nav className="section-nav" aria-label="Commuter sections">
      {nav.map(([id,Icon,label])=><button key={id} className={section===id?'active':''}
        aria-current={section===id?'page':undefined} onClick={()=>{navigate(id);setMotionKey(value=>value+1)}}>
        <Icon size={16}/>{label}</button>)}
      <span className={`connection-mode ${connectionMode.state}`}>
        <i/>{connectionMode.label}
      </span>
    </nav>
    <main className="content" ref={contentRef}>
        {section==='overview'&&<>
          <div className="page-heading"><div><div className="eyebrow">JOURNEY MONITOR</div><h1>Transfer overview</h1><p>Live rail data, station routing, and connection risk in one view.</p></div></div>
          {hub&&<BentoDashboard settings={settings} update={update} hub={hub} first={first} second={second}
            trip={dashboardTrip} liveJourney={lokoEnabled?loko.trip?.journey:null} monitor={lokoEnabled?loko:null}
            route={route} connectionMinutes={activeGap} liveConnection={liveGap!==null}
            sampleMode={sampleMode} onSetup={()=>navigate('setup')} onAlerts={()=>navigate('alerts')} mapError={mapError}/>}
        </>}
        {section==='setup'&&<TripForm {...{settings,update,hub,first,second,valid,save,busy}}
          liveJourney={loko.trip?.journey} liveLoading={loko.loading} liveError={loko.error} departureDeparted={departureDeparted} onRefreshLive={loko.refresh}
          onStationSelect={selectStation} onScheduleLoaded={loadStationSchedule} onRequestLiveSchedule={requestLiveSchedule}/>}
        {section==='alerts'&&<AlertSettings {...{settings,update,valid,save,busy}}/>}
        {section==='replay'&&<Suspense fallback={<p>Loading Replay Lab…</p>}>
          <ReplayLabPage journeyMap={selected&&hub?{stationCode:hub.code,stationName:hub.name,
            fromPf:settings.fromPf,toPf:settings.toPf,fromPosition:settings.fromPosition,
            toPosition:settings.toPosition,profile:settings.profile,familiar:settings.familiar,route}:null}/>
        </Suspense>}
        {error&&<div className="error" role="alert">{error}</div>}
        <footer className="app-footer">Fog Mode · Rail data is provided by selected live API feeds.</footer>
    </main>
  </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
