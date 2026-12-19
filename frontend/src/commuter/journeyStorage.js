const KEY='fog-mode-journey-v1';

export function readJourney(storage) {
  try {
    const saved=JSON.parse(storage.getItem(KEY));
    const s=saved?.settings;
    if(!s||!/^\d{4}-\d{2}-\d{2}$/.test(s.date)||!Number.isFinite(Date.parse(s.date))||
      !/^[A-Z0-9]{2,8}$/.test(s.station)||!s.first||!s.second)return null;
    if(saved.remoteHub&&(!Array.isArray(saved.remoteHub.trains)||
      ![s.first,s.second].every(no=>saved.remoteHub.trains.some(t=>t.no===no))))return null;
    return saved;
  } catch {return null}
}

export function writeJourney(storage,settings,hub) {
  try {
    const {station,first,second,date,fromPf,toPf,fromPosition,toPosition,profile,familiar,sensitivity}=settings;
    const remoteHub=hub?.remote?{code:hub.code,name:hub.name,remote:true,
      trains:hub.trains.filter(t=>t.no===first||t.no===second)}:null;
    storage.setItem(KEY,JSON.stringify({settings:{station,first,second,date,fromPf,toPf,fromPosition,
      toPosition,profile,familiar,sensitivity},remoteHub}));
  } catch {}
}
