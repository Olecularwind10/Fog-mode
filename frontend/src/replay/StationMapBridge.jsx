import React from "react";
import {ImageOff} from "lucide-react";
import { StationMap } from "../commuter/StationMap";
import { estimatedBuffer } from "../commuter/liveDecision";
import { getStationImage } from "./stationImages";

function UnmappedTransfer({code,fromPf,toPf,profile,familiar}) {
  const known=fromPf!==null&&fromPf!==undefined&&toPf!==null&&toPf!==undefined&&
    !['','—','-'].includes(String(fromPf).trim())&&!['','—','-'].includes(String(toPf).trim());
  const same=known&&String(fromPf).trim().toUpperCase()===String(toPf).trim().toUpperCase();
  const buffer=known?estimatedBuffer(fromPf,toPf,profile,familiar):null;
  return <section className="bento-tile station-map replay-route-map unmapped-transfer" data-slot="e" data-bento-tile>
    <div className="panel-head"><div><h2>Station transfer map</h2><p>{code} · Estimated layout</p></div></div>
    {known?<div className="unmapped-diagram">
      <svg viewBox="0 0 520 180" role="img" aria-label={same?'Transfer on the same platform':`Illustrative transfer from platform ${fromPf} to platform ${toPf}`}>
        <rect x="30" y="35" width={same?460:200} height="36" rx="12" className="unmapped-platform"/>
        {!same&&<rect x="290" y="109" width="200" height="36" rx="12" className="unmapped-platform"/>}
        <text x={same?125:130} y="58" textAnchor="middle">PF {fromPf}</text>
        {same?<><circle cx="195" cy="53" r="6" className="unmapped-dot"/><circle cx="345" cy="53" r="6" className="unmapped-dot"/>
          <path d="M195 53 H345" className="unmapped-path"/></>:
          <><path d="M180 53 H260 V127 H335" className="unmapped-path"/>
            <circle cx="180" cy="53" r="6" className="unmapped-dot"/><circle cx="335" cy="127" r="6" className="unmapped-dot"/>
            <text x="390" y="132" textAnchor="middle">PF {toPf}</text>
            <text x="274" y="94" className="unmapped-label">Access unknown</text></>}
      </svg>
    </div>:<p className="map-notice">Platform information is unavailable for this journey.</p>}
    <div className="map-metrics">
      <div>Transfer buffer <b>{buffer?.mu_buf_min??'—'} min</b></div>
      <div>Doubt <b>±{buffer?.sigma_buf_min??'—'} min</b></div>
    </div>
    <p className="map-disclaimer">Illustrative connection only. Platform geometry and access facilities have not been mapped for this selection. The buffer uses the platform-distance estimate.</p>
  </section>;
}

export function StationMapBridge({ run, stationCode, profile, journeyMap, mapSource='scenario', onMapSourceChange }) {
  if (!run) return null;
  const useJourney=mapSource==='journey'&&Boolean(journeyMap);
  const route=useJourney?journeyMap.route:run.walk_route;
  const code=useJourney?journeyMap.stationCode:stationCode||route?.station_code||run.transfer_station;
  const name=useJourney?journeyMap.stationName:route?.station_name||code;
  const fromPf=useJourney?journeyMap.fromPf:run.from_pf;
  const toPf=useJourney?journeyMap.toPf:run.to_pf;
  const stationImageUrl = getStationImage(code, name);
  const graph = {
    ...(route || {}),
    station_code: code,
    station_name: name,
    platforms: [...new Set([fromPf,toPf].filter(Boolean).map(String))],
    svg_viewbox: route?.svg_viewbox || { width: 920, height: 420 },
    schematic_note: route?.schematic_note || "Illustrative replay station route",
  };
  const settings = {
    fromPf: String(fromPf || ""),
    toPf: String(toPf || ""),
    fromPosition: useJourney?journeyMap.fromPosition:"front",
    toPosition: useJourney?journeyMap.toPosition:"front",
  };
  const routeMap=route?.nodes&&!route.is_fallback_heuristic?<StationMap graph={graph} route={route} settings={settings} update={()=>{}}
    readOnly className="bento-tile station-map replay-route-map" tileSlot="e" tileLabel={useJourney?`Journey · ${journeyMap.profile}`:`Replay · ${profile}`} stationImageUrl={false}/>:
    <UnmappedTransfer code={code} fromPf={fromPf} toPf={toPf}
      profile={useJourney?journeyMap.profile:profile} familiar={useJourney?(journeyMap.familiar??true):true}/>;
  return <div className="replay-station-pair">
    {routeMap}
    <section className="bento-tile replay-reference-map" data-slot="c" data-bento-tile>
      <div className="panel-head"><div><h2>Station reference map</h2><p>{graph.station_name} · {code}</p></div></div>
      {journeyMap&&<label className="reference-map-source">Map source
        <select value={useJourney?'journey':'scenario'} onChange={e=>onMapSourceChange?.(e.target.value)}>
          <option value="journey">Selected journey</option><option value="scenario">Replay scenario</option>
        </select>
      </label>}
      <small>{useJourney?'Showing the selected journey’s station.':'Showing the replay scenario’s station.'}</small>
      {stationImageUrl?<a className="reference-map-image" href={stationImageUrl} target="_blank" rel="noreferrer"
        aria-label={`Open full map for ${graph.station_name}`}>
        <img src={stationImageUrl} alt={`${graph.station_name} station wayfinding map`}/>
      </a>:<div className="reference-map-empty">
        <ImageOff size={28} aria-hidden="true"/>
        <strong>Reference image unavailable</strong>
        <span>No image has been added for {code||'this station'} yet.</span>
      </div>}
      {stationImageUrl&&<small>Reference image · Select to open full size</small>}
    </section>
  </div>;
}
