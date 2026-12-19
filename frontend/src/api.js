const base=import.meta.env.VITE_API_BASE_URL?.replace(/\/$/,'');
export const isLive=Boolean(base);
async function request(path,options) {
  const res=await fetch(base+path,{...options,headers:{'Content-Type':'application/json',...options?.headers}});
  if (!res.ok) throw new Error('Service unavailable ('+res.status+')');
  return res.json();
}
export async function createTrip(settings,first,second) {
  const input={
    station_code:settings.station, first_train:first.no, second_train:second.no,
    journey_date:settings.date, from_pf:first.pf, to_pf:second.pf,
    profile:settings.profile, familiar:settings.familiar, sensitivity:settings.sensitivity,
    email:settings.email, telegram_chat_id:settings.telegramOn?settings.telegram:undefined
  };
  if (base) return request('/trips',{method:'POST',body:JSON.stringify(input)});
  const extra=({light:0,luggage:2,senior:3,lift_only:2}[settings.profile]??0)+(settings.familiar?0:1);
  const margin=7-extra;
  const probability=({7:.12,6:.16,5:.20,4:.26,3:.31})[margin]??.31;
  return {trip_id:'demo-trip',alert_state:probability>=(settings.sensitivity==='cautious'?.30:.35)?'AT_RISK':'WATCHING',p_miss:probability,margin_min:margin,
    sigma_eff:6,stale_min:0,next_poll_at:new Date(Date.now()+120000).toISOString()};
}
export async function getTrip(id) {
  return request('/trips/'+encodeURIComponent(id));
}
