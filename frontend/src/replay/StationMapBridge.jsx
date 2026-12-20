import React from "react";
import { StationMap } from "../commuter/StationMap";
import { getStationImage } from "./stationImages";

export function StationMapBridge({ run, stationCode, profile }) {
  const route = run?.walk_route;
  if (!run) return null;
  const stationImageUrl = getStationImage(stationCode, route?.station_name);
  const graph = {
    ...(route || {}),
    station_code: stationCode,
    station_name: route?.station_name || stationCode,
    platforms: [...new Set([String(run.from_pf), String(run.to_pf)].filter(Boolean))],
    svg_viewbox: route?.svg_viewbox || { width: 920, height: 420 },
    schematic_note: route?.schematic_note || "Illustrative replay station route",
  };
  const settings = {
    fromPf: String(run.from_pf || ""),
    toPf: String(run.to_pf || ""),
    fromPosition: "front",
    toPosition: "front",
  };
  if(route?.nodes)return <StationMap graph={graph} route={route} settings={settings} update={()=>{}}
    readOnly className="bento-tile station-map w2 h2" tileSlot="e" tileLabel={`P1 · ${profile}`} stationImageUrl={stationImageUrl}/>;
  return <section className="bento-tile station-map map-replay-fallback w2 h2" data-slot="e" data-bento-tile>
    <h2>Station transfer · {stationCode}</h2>
    <div className="map-placeholder">
      <div className="track"><span>PF {run.from_pf}</span><i/><span>Transfer</span><i/><span>PF {run.to_pf}</span></div>
      <small>Illustrative route unavailable in this replay snapshot.</small>
    </div>
    <p>{route?.route_summary||'Illustrative route data is not available.'} · {route?.mu_buf_min??'—'} min buffer</p>
    <span className="lift-badge">{route?.uses_step_free_only?'Lift / step-free route':'Fastest route'} · {profile}</span>
    {stationImageUrl && (
      <div className="station-photo-wrap">
        <img src={stationImageUrl} alt={`${route?.station_name || stationCode} wayfinding map`} className="station-photo"/>
      </div>
    )}
  </section>;
}
