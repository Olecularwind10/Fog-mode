import {apiProfile,tripRequest} from './apiContracts';

const base=import.meta.env.VITE_API_BASE_URL?.replace(/\/$/,'');
export const isLive=Boolean(base);
async function request(path,options) {
  const res=await fetch(base+path,{...options,headers:{'Content-Type':'application/json',...options?.headers}});
  if (!res.ok) {
    const detail=await res.json().catch(()=>null);
    throw new Error(detail?.error||'Service unavailable ('+res.status+')');
  }
  return res.json();
}
export async function createTrip(settings,first,second) {
  if (base) return request('/trips',{method:'POST',body:JSON.stringify(tripRequest(settings,first,second))});
  return {trip_id:'demo-trip'};
}
export async function getMap(settings) {
  const query=new URLSearchParams({from_pf:settings.fromPf,to_pf:settings.toPf,
    profile:apiProfile(settings.profile),from_position:settings.fromPosition,to_position:settings.toPosition,
    familiar:settings.familiar});
  return request('/stations/'+encodeURIComponent(settings.station)+'/map?'+query);
}
export async function getTrip(id) {
  return request('/trips/'+encodeURIComponent(id));
}
