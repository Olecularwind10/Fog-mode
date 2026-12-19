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
  return train?.arr_time || train?.time || '';
}

function departureTime(train) {
  return train?.dep_time || train?.time || '';
}

function normalizeTrainResults(results) {
  const records=Array.isArray(results)?results:[results];
  return records.flatMap(record=>{
    if(!record || typeof record!=='object')return [];
    if(record.number&&record.name)return [{no:String(record.number),name:String(record.name)}];
    return Object.entries(record).map(([no,name])=>({no:String(no),name:String(name)}));
  });
}

export function TripForm({settings:s,update,hub,first,second,valid,save,busy,onStationSelect,onScheduleLoaded,onRequestLiveSchedule}) {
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
  const [trainResults,setTrainResults]=useState({arrival:[],departure:[]});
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
      setTrainResults({arrival:[],departure:[]});
      return;
    }
    let active=true;
    setTrainSearching('Loading timetable…');
    setTrainResults({arrival:[],departure:[]});
    fetchLokoStationSchedule(hub.code).then(response=>{
      if(!active)return;
      const trains=(response.trains||[]).map(train=>({
        no:String(train.train_number),
        name:train.train_name||String(train.train_number),
        arr_time:train.arr_time||'',
        dep_time:train.dep_time||'',
        time:train.dep_time||train.arr_time||'',
        pf:train.platform||'—',
        day_num:train.day_num,
        runs_on:train.runs_on,
        src_code:train.src_code,
        dst_code:train.dst_code,
        remote:true
      }));
      const results={
        arrival:trains.filter(train=>parseTime(arrivalTime(train))!==null),
        departure:trains.filter(train=>parseTime(departureTime(train))!==null)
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
  },[hub?.code,hub?.remote]);

  const arrivals=hub?.remote?trainResults.arrival:hub?.trains||[];
  const departures=hub?.remote?trainResults.departure:hub?.trains||[];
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
        {matched&&<small>{key==='first'?'Arrival':'Departure'} {key==='first'?arrivalTime(matched):departureTime(matched)} · PF {matched.pf||'—'}</small>}
        {!matched&&lookup.name&&<small className="search-error">Train found, but not scheduled at {hub?.name||hub?.code}.</small>}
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
    <form className="panel form-panel" onSubmit={save}>
      <div className="panel-head"><div className="panel-icon"><Route size={20}/></div><div><h2>Two-leg journey</h2><p>Scheduled times follow your selected services.</p></div></div>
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
        <label>Journey date<input required type="date" value={s.date} onChange={e=>update({date:e.target.value})}/></label>
        {trainInput('first','Train 1 · arrival',first,arrivals)}
        {trainInput('second','Train 2 · departure',second,departures)}
      </div>
      <div className="form-note">{hub?.remote&&trainSearching==='Loading timetable…'?'Loading station timetable…':hub?.remote&&trainSearching?'Station timetable unavailable: '+trainSearching:`Arrival ${arrivalTime(first)||'—'} · PF ${first?.pf||'—'}  →  Departure ${departureTime(second)||'—'}${second&&first&&parseTime(departureTime(second))<=parseTime(arrivalTime(first))?' (+1 day)':''} · PF ${second?.pf||'—'}`}</div>
      {!valid&&<div className="error">Train 2 must depart 15 minutes to 12 hours after Train 1.</div>}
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
