import React from "react";

export function StationMapBridge({ run, stationCode, profile }) {
  const route = run?.walk_route;
  if (!run) return null;
  return (
    <section className="station-map panel">
      <h2>Station transfer · {stationCode}</h2>
      <div className="map-placeholder">
        <div className="track"><span>PF {run.from_pf}</span><i/><span>Transfer</span><i/><span>PF {run.to_pf}</span></div>
        <small>P3 StationMapSVG component is not present in this repository snapshot.</small>
      </div>
      <p>{route?.route_summary || "Illustrative schematic route"} · {route?.mu_buf_min} min buffer</p>
      <span className={"lift-badge " + (route?.uses_step_free_only ? "enabled" : "")}>
        {route?.uses_step_free_only ? "Lift / step-free route" : "Fastest route"} · {profile}
      </span>
    </section>
  );
}
