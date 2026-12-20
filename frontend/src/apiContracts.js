export function apiProfile(profile) {
  return ({light:'solo',luggage:'heavy_luggage'})[profile]??profile??'solo';
}

function stationTime(date,time) {
  if(!/^\d{4}-\d{2}-\d{2}$/.test(date??'')||!/^\d{1,2}:\d{2}$/.test(time??''))return null;
  const [hour,minute]=time.split(':').map(Number);
  if(hour>23||minute>59)return null;
  const epoch=Date.parse(`${date}T${String(hour).padStart(2,'0')}:${String(minute).padStart(2,'0')}:00+05:30`);
  return Number.isFinite(epoch)?epoch/1000:null;
}

export function tripRequest(settings,first,second) {
  const arrival=stationTime(settings.date,first?.arr_time||first?.time);
  let departure=stationTime(settings.date,second?.dep_time||second?.time);
  if(arrival===null||departure===null)throw new Error('Both station times are required.');
  if(departure<=arrival)departure+=86400;
  return {
    transfer_station:settings.station,leg1_train:first.no,leg2_train:second.no,
    journey_date:settings.date,scheduled_arr_epoch:arrival,leg2_dep_epoch:departure,
    from_pf:settings.fromPf,to_pf:settings.toPf,from_position:settings.fromPosition,
    to_position:settings.toPosition,profile:apiProfile(settings.profile),
    familiar:settings.familiar,sensitivity:settings.sensitivity,
    email:settings.email,telegram_chat_id:settings.telegramOn?settings.telegram:undefined,
    mode:'sim',scenario_id:'dense_fog_dropout'
  };
}
