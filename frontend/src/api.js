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
    journey_date:settings.date, from_pf:settings.fromPf, to_pf:settings.toPf,
    from_position:settings.fromPosition, to_position:settings.toPosition,
    profile:settings.profile, familiar:settings.familiar, sensitivity:settings.sensitivity,
    email:settings.email, telegram_chat_id:settings.telegramOn?settings.telegram:undefined
  };
  if (base) return request('/trips',{method:'POST',body:JSON.stringify(input)});
  return {trip_id:'demo-trip'};
}
export async function getMap(settings) {
  const query=new URLSearchParams({from_pf:settings.fromPf,to_pf:settings.toPf,
    profile:settings.profile,from_position:settings.fromPosition,to_position:settings.toPosition,
    familiar:settings.familiar});
  return request('/stations/'+encodeURIComponent(settings.station)+'/map?'+query);
}
export async function getTrip(id) {
  return request('/trips/'+encodeURIComponent(id));
}
