import React, {useEffect, useState} from 'react';
import {ArrowRight, Bell, Route} from 'lucide-react';
import {fetchLokoStationSchedule, searchStations, searchTrains} from '../replay/lokoApi';
import {stations} from './data';

function parseTime(value) {
  if (!value || !/^\d{1,2}:\d{2}$/.test(value)) return null;
  const [hours, minutes] = value.split(':').map(Number);
  return hours * 60 + minutes;
}

function arrivalTime(train) {
  if (train?.remote) return train.arr_time || '';
  return train?.arr_time || train?.time || '';
}

function departureTime(train) {
  if (train?.remote) return train.dep_time || '';
  return train?.dep_time || train?.time || '';
}

function formatLiveClock(timestamp) {
  if (!Number.isFinite(timestamp)) return '';
  return new Intl.DateTimeFormat('en-GB',{
    timeZone:'Asia/Kolkata',hour:'2-digit',minute:'2-digit',hourCycle:'h23'
  }).format(timestamp);
}

function liveStatusText(live,leg,station) {
  if(!live?.status)return '';
  if(live.departed)return `Departed from ${station}`;
  if(live.arrived)return `Arrived at ${station}`;
  if(live.status==='running')return leg==='second'?`Running · not departed from ${station}`:'Running';
  if(live.status==='not_started')return 'Not started';
  if(live.status==='end')return 'Service completed';
  return '';
}

function normalizeTrainResults(results) {
  const records=Array.isArray(results)?results:[results];
  return records.flatMap(record=>{
    if(!record || typeof record!=='object')return [];
    if(record.number&&record.name)return [{no:String(record.number),name:String(record.name)}];
    return Object.entries(record).map(([no,name])=>({no:String(no),name:String(name)}));
  });
}

export function TripForm({settings:s,update,hub,first,second,valid,save,busy,liveJourney,liveLoading,liveError,departureDeparted,onRefreshLive,onStationSelect,onScheduleLoaded,onRequestLiveSchedule}) {
  const [stationQuery,setStationQuery]=useState(hub?.name || '');
  const [stationResults,setStationResults]=useState([]);
  const [stationSearchActive,setStationSearchActive]=useState(false);
  const [stationSearching,setStationSearching]=useState(false);
  const [stationSearchError,setStationSearchError]=useState('');
  const [trainNumbers,setTrainNumbers]=useState({first:'',second:''});
  const [trainLookup,setTrainLookup]=useState({
    first:{name:'',loading:false,error:''},
    second:{name:'',loading:false,error:''}
  });
  const [trainResults,setTrainResults]=useState({arrival:[],departure:[],source:''});
  const [trainSearching,setTrainSearching]=useState('');

  useEffect(()=>{
    setStationQuery(hub?.name || '');
  },[s.station,hub?.name]);

  useEffect(()=>{
    setTrainNumbers({first:'',second:''});
    setTrainLookup({
      first:{name:'',loading:false,error:''},
      second:{name:'',loading:false,error:''}
    });
  },[s.station]);

  useEffect(()=>{
    const query=stationQuery.trim();
    if(!stationSearchActive || query.length<2 || query.toUpperCase()===s.station) {
      setStationResults([]);
      setStationSearching(false);
      return;
    }
    let active=true;
    const timer=window.setTimeout(()=>{
      setStationSearching(true);
      setStationSearchError('');
      searchStations(query).then(items=>{
        if(active) setStationResults(Array.isArray(items)?items:[]);
      }).catch(error=>{
        if(active) {
          setStationResults([]);
          setStationSearchError(error.message);
        }
      }).finally(()=>{if(active)setStationSearching(false)});
    },300);
    return ()=>{active=false;window.clearTimeout(timer)};
  },[stationQuery,s.station,stationSearchActive]);

  useEffect(()=>{
    if(!hub || !hub.remote) {
      setTrainResults({arrival:[],departure:[],source:''});
      return;
    }
    let active=true;
    setTrainSearching('Loading timetable…');
    setTrainResults({arrival:[],departure:[],source:''});
    fetchLokoStationSchedule(hub.code,s.date).then(response=>{
      if(!active)return;
      const trains=(response.trains||[]).map(train=>({
        no:String(train.train_number),
        name:train.train_name||String(train.train_number),
        arr_time:train.arr_time||'',
        dep_time:train.dep_time||'',
        pf:train.platform||'—',
        day_num:train.day_num,
        runs_on:train.runs_on,
        src_code:train.src_code,
        dst_code:train.dst_code,
        remote:true
      }));
      const results={
        arrival:trains.filter(train=>parseTime(arrivalTime(train))!==null),
        departure:trains.filter(train=>parseTime(departureTime(train))!==null),
        source:response.source||'loko'
      };
      setTrainResults(results);
      onScheduleLoaded?.({
        code:hub.code,
        name:response.station_name||hub.name,
        remote:true,
        trains
      });
      setTrainSearching('');
    }).catch(error=>{if(active)setTrainSearching(error.message)});
    return ()=>{active=false};
  },[hub?.code,hub?.remote,s.date]);

  const arrivals=hub?.remote?trainResults.arrival:hub?.trains||[];
  const departures=hub?.remote?trainResults.departure:hub?.trains||[];
  const liveArrival=liveJourney?.arrival?.estimatedAt;
  const liveDeparture=liveJourney?.departure?.estimatedAt;
  const liveGap=Number.isFinite(liveArrival)&&Number.isFinite(liveDeparture)
    ?(liveDeparture-liveArrival)/60000:null;
  const scheduledArrival=parseTime(arrivalTime(first));
  const scheduledDeparture=parseTime(departureTime(second));
  const scheduledGap=scheduledArrival===null||scheduledDeparture===null?null:
    (scheduledDeparture>scheduledArrival?scheduledDeparture-scheduledArrival:scheduledDeparture+1440-scheduledArrival);
  const displayedGap=liveGap??scheduledGap;
  const localMatches=stationSearchActive&&stationQuery.trim().length>=2
    ?stations.filter(st=>st.name.toLowerCase().includes(stationQuery.trim().toLowerCase())||st.code.toLowerCase().includes(stationQuery.trim().toLowerCase()))
    :[];
  const matches=[...localMatches,...stationResults.filter(st=>!localMatches.some(local=>local.code===st.code))];

  function chooseStation(station) {
    setStationQuery(`${station.name} (${station.code})`);
    setStationSearchActive(false);
    setStationResults([]);
    setStationSearchError('');
    onStationSelect({code:station.code,name:station.name,remote:!stations.some(st=>st.code===station.code)});
  }

  function updateLeg(key,value) {
    update({[key]:value});
  }

  function trainInput(key,label,selected,options) {
    const lookup=trainLookup[key];
    const number=trainNumbers[key]||selected?.no||'';
    const matched=options.find(train=>train.no===number);
    const name=matched?.name||(selected?.no===number?selected.name:'')||lookup.name;
    const live=liveJourney?.[key==='first'?'arrival':'departure'];
    const scheduled=key==='first'?arrivalTime(matched):departureTime(matched);
    const estimated=live?.estimatedAt!==null&&live?.estimatedAt!==undefined;
    const shownTime=estimated?formatLiveClock(live.estimatedAt):scheduled;
    const actual=key==='first'?live?.arrived:live?.departed;
    const timeLabel=actual?'Actual':estimated?(live.stale?'Last est.':'Est.'):'Scheduled';
    const statusText=liveStatusText(live,key,hub?.name||hub?.code||'the station');
    return <label key={key}>{label}
      <input type="text" inputMode="numeric" autoComplete="off" maxLength="6"
        placeholder="Enter train number" value={number}
        aria-label={`${label} train number`}
        onChange={event=>{
          const value=event.target.value.replace(/\D/g,'').slice(0,6);
          setTrainNumbers(current=>({...current,[key]:value}));
          setTrainLookup(current=>({...current,[key]:{name:'',loading:false,error:''}}));
          const match=options.find(train=>train.no===value);
          updateLeg(key,match?.no||'');
          if(value.length>=2&&!hub?.remote)onRequestLiveSchedule?.();
        }}/>
      {lookup.loading&&<small>Looking up train number…</small>}
      {name&&<span className="train-lookup-result"><b>{name}</b>
        {matched&&<small>{timeLabel} {shownTime||'—'} · PF {live?.platform||matched.pf||'—'}
          {estimated&&<span className="leg-schedule">Scheduled {scheduled||'—'} · {live.delay>0?'+':''}{live.delay??'—'} min</span>}
          {statusText&&<span className="leg-schedule">{statusText}{live.updatedAt?` · Updated ${formatLiveClock(live.updatedAt)} IST`:''}</span>}
          {!estimated&&liveLoading&&<span className="leg-schedule">Checking live estimate…</span>}
          {!estimated&&!liveLoading&&liveError&&<span className="leg-schedule">Live estimate unavailable; scheduled time shown.</span>}
        </small>}
        {!matched&&lookup.name&&<small className="search-error">Train found, but no scheduled {key==='first'?'arrival at':'departure from'} {hub?.name||hub?.code}.</small>}
      </span>}
      {!lookup.loading&&lookup.error&&<small className="search-error">{lookup.error}</small>}
      {!lookup.loading&&!lookup.error&&number.length>=2&&!name&&<small>No train found for this number.</small>}
    </label>;
  }

  useEffect(()=>{
    const sync=(key,number,options)=>{
      if(!number)return;
      const match=options.find(train=>train.no===number);
      if(match&&key==='first'&&s.first!==match.no) {
        const arrive=parseTime(arrivalTime(match));
        const currentDeparture=departures.find(train=>train.no===s.second);
        const depart=parseTime(departureTime(currentDeparture));
        const currentGap=arrive===null||depart===null?null:(depart>arrive?depart-arrive:depart+1440-arrive);
        const compatible=currentGap!==null&&currentGap>=15&&currentGap<=720;
        const replacement=compatible?currentDeparture:departures.map(train=>{
          const departure=parseTime(departureTime(train));
          const gap=arrive===null||departure===null?null:(departure>arrive?departure-arrive:departure+1440-arrive);
          return {train,gap};
        }).filter(item=>item.gap!==null&&item.gap>=15&&item.gap<=240)
          .sort((a,b)=>a.gap-b.gap)[0]?.train;
        update({first:match.no,second:replacement?.no||''});
      } else if(match&&s[key]!==match.no)updateLeg(key,match.no);
      if(match&&trainLookup[key].name!==match.name) {
        setTrainLookup(current=>({...current,[key]:{name:match.name,loading:false,error:''}}));
      }
    };
    sync('first',trainNumbers.first,arrivals);
    sync('second',trainNumbers.second,departures);
  },[trainNumbers.first,trainNumbers.second,arrivals,departures,s.first,s.second]);

  useEffect(()=>{
    const fields=[
      {key:'first',number:trainNumbers.first},
      {key:'second',number:trainNumbers.second}
    ].filter(field=>field.number.length>=2);
    if(!fields.length)return undefined;
    let active=true;
    const timers=fields.map(({key,number})=>window.setTimeout(()=>{
      setTrainLookup(current=>({...current,[key]:{name:'',loading:true,error:''}}));
      searchTrains(number).then(response=>{
        if(!active)return;
        const found=normalizeTrainResults(response).find(train=>train.no===number);
        setTrainLookup(current=>({...current,[key]:{
          name:found?.name||'',
          loading:false,
          error:found?'':'Train number not found.'
        }}));
      }).catch(error=>{
        if(active)setTrainLookup(current=>({...current,[key]:{name:'',loading:false,error:error.message}}));
      });
    },350));
    return ()=>{active=false;timers.forEach(timer=>window.clearTimeout(timer))};
  },[trainNumbers.first,trainNumbers.second]);

  return <>
    <div className="page-heading"><div><div className="eyebrow">JOURNEY SETUP</div><h1>Plan your transfer</h1><p>Choose two services at the same junction.</p></div></div>
    <form className="panel form-panel bento-tile" data-slot="n" data-bento-tile onSubmit={event=>{
      if(departureDeparted){event.preventDefault();return}
      save(event);
    }}>
      <div className="panel-head"><div className="panel-icon"><Route size={20}/></div><div><h2>Two-leg journey</h2><p>Live estimates are shown when Loko has a fresh report; scheduled times are the fallback.</p></div></div>
      <div className="fields">
        <label className="station-search-field">Transfer station
          <input type="search" value={stationQuery} placeholder="Search any station by name or code"
            onChange={event=>{setStationQuery(event.target.value);setStationSearchActive(true)}} aria-label="Search transfer stations"/>
          {(matches.length>0||stationSearching||stationSearchError)&&<div className="station-search-results" role="listbox">
            {stationSearching&&<span>Searching stations…</span>}
            {matches.map(station=><button type="button" role="option" key={station.code}
              onClick={()=>chooseStation(station)}>{station.name} <small>({station.code})</small></button>)}
            {stationSearchError&&<span className="search-error">{stationSearchError}</span>}
          </div>}
          <small>Search demo stations or the Indian Railways station directory</small>
        </label>
        {trainInput('first','Train 1 · arrival',first,arrivals)}
        {trainInput('second','Train 2 · departure',second,departures)}
      </div>
      <div className="form-note">{hub?.remote&&trainSearching==='Loading timetable…'?'Loading station timetable…':hub?.remote&&trainSearching?'Station timetable unavailable: '+trainSearching:
        `${liveJourney?.arrival?.estimatedAt!=null?'Est. ':'Scheduled '}${liveJourney?.arrival?.estimatedAt!=null?formatLiveClock(liveJourney.arrival.estimatedAt):arrivalTime(first)||'—'} · PF ${liveJourney?.arrival?.platform||first?.pf||'—'}  →  ${liveJourney?.departure?.estimatedAt!=null?'Est. ':'Scheduled '}${liveJourney?.departure?.estimatedAt!=null?formatLiveClock(liveJourney.departure.estimatedAt):departureTime(second)||'—'}${second&&first&&parseTime(departureTime(second))<=parseTime(arrivalTime(first))?' (+1 day)':''} · PF ${liveJourney?.departure?.platform||second?.pf||'—'}${liveLoading?' · Checking live estimates…':liveError?' · Scheduled times (live unavailable)':''}${trainResults.source==='offline'?' · Offline timetable (scheduled only)':''}`}</div>
      {liveError&&<div className="form-note" role="status">Live status update: {liveError} <button type="button" className="secondary" onClick={onRefreshLive}>Refresh live times</button></div>}
      {departureDeparted&&<div className="error" role="alert">Train 2 has already departed {hub?.name||hub?.code}. Choose another departure.</div>}
      {!valid&&!departureDeparted&&<div className="error">{displayedGap===null?'Select two trains with a known connection time.':`These times leave ${Math.round(displayedGap)} minutes to transfer. Allow at least 15 minutes and no more than 12 hours.`}</div>}
      <button className="primary" disabled={busy||!valid||departureDeparted}>Save journey <ArrowRight size={16}/></button>
    </form>
  </>;
}
export function AlertSettings({settings:s,update,valid,save,busy}) {
  return <>
    <div className="page-heading"><div><div className="eyebrow">NOTIFICATIONS</div><h1>Alert settings</h1><p>Choose your notification channels and sensitivity.</p></div></div>
    <form className="panel form-panel bento-tile" data-slot="n" data-bento-tile onSubmit={save}>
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
