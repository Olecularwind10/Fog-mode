import {useEffect, useRef, useState} from 'react';
import {evaluateSample, fetchMonitorSample} from './lokoMonitor.js';

// Loko asks clients to avoid repeated calls. Automatic polling is available
// only for deployments with partner access configured by the operator.
const configuredSeconds=Number(import.meta.env.VITE_LOKO_AUTHORIZED_POLL_SECONDS);
const authorizedInterval=Number.isFinite(configuredSeconds)&&configuredSeconds>=60?configuredSeconds*1000:null;
export function useLokoMonitor(enabled,settings,first,second,route) {
  const [view,setView]=useState({trip:null,loading:false,error:''});
  const [refresh,setRefresh]=useState(0);
  const history=useRef({key:null,state:undefined,updatedAt:null,sample:null,lastFetch:0,nextCheck:null});
  useEffect(()=>{
    let active=true,busy=false,sample=null,nextCheck=null;
    if(!enabled||!first||!second) {
      history.current={key:null,state:undefined,updatedAt:null,sample:null,lastFetch:0,nextCheck:null};
      setView({trip:null,loading:false,error:''});
      return ()=>{active=false};
    }
    const key=JSON.stringify([settings.station,settings.date,first.no,second.no,settings.fromPf,
      settings.toPf,settings.fromPosition,settings.toPosition,settings.profile,settings.familiar,settings.sensitivity]);
    if(history.current.key!==key)history.current={key,state:undefined,updatedAt:null,sample:null,lastFetch:0,nextCheck:null};
    sample=history.current.sample;
    nextCheck=history.current.nextCheck;
    setView(old=>({trip:sample?old.trip:null,loading:true,error:''}));
    async function poll() {
      if(!active||busy||document.hidden)return;
      busy=true;
      setView(old=>({...old,loading:true,error:''}));
      try {
        const fetched=await fetchMonitorSample(settings,first,second);
        if(!active)return;
        sample=fetched;
        const isNewUpdate=sample.incoming.updatedAt!==history.current.updatedAt;
        const trip=evaluateSample(sample,settings,route,Date.now(),history.current.state,isNewUpdate);
        nextCheck=trip.next_poll_at;
        history.current={key,state:trip.state,updatedAt:sample.incoming.updatedAt,
          sample,lastFetch:Date.now(),nextCheck};
        const error=fetched.errors?.outgoing
          ?`Train 2 live status unavailable: ${fetched.errors.outgoing}`:'';
        setView({trip,loading:false,error});
      } catch(error) {
        if(!active)return;
        setView(old=>({trip:old.trip,loading:false,error:error.message||'Unable to retrieve Loko status.'}));
      } finally {busy=false}
    }
    function visibility() {
      // Returning to the overview is a user action. Respect Loko's cache window.
      if(!document.hidden&&Date.now()-history.current.lastFetch>=60000)poll();
    }
    document.addEventListener('visibilitychange',visibility);
    window.addEventListener('focus',visibility);
    // Recalculate uncertainty locally as the feed ages. This makes no API calls.
    let lastAutomaticCheck=Date.now();
    const timer=setInterval(()=>{
      if(!active||document.hidden)return;
      if(authorizedInterval&&Date.now()-lastAutomaticCheck>=authorizedInterval) {
        lastAutomaticCheck=Date.now();poll();
      }
      if(!sample)return;
      const trip=evaluateSample(sample,settings,route,Date.now(),history.current.state,false);
      setView(old=>({...old,trip:{...trip,next_poll_at:nextCheck}}));
    },60000);
    poll();
    return ()=>{active=false;clearInterval(timer);document.removeEventListener('visibilitychange',visibility);window.removeEventListener('focus',visibility)};
  },[enabled,settings,first,second,route,refresh]);
  return {...view,automatic:Boolean(authorizedInterval),refresh:()=>setRefresh(n=>n+1)};
}
