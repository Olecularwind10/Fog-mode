import React from "react";

export function WhyInspector({ run, fogResults, naiveResults, cursor, onCursor }) {
  const fog = fogResults[cursor];
  const naive = naiveResults[cursor];
  if (!fog) return null;
  const nextSent = fogResults.findIndex((item, index) => index > cursor && item.alert_sent);
  const nextSuppressed = fogResults.findIndex((item, index) => index > cursor && item.decision?.startsWith("SUPPRESSED"));
  return (
    <section className="inspector panel">
      <div className="inspector-head"><span>Poll #{fog.poll_index}</span><b>{fog.clock_label}</b><span className={"decision " + (fog.decision || "").toLowerCase()}>{fog.decision}</span></div>
      <div className="comparison"><div><small>Fog Mode</small><b>{fog.state}</b></div><div><small>Naive rule</small><b>{naive?.alert_state}</b></div></div>
      <p className="reason">{fog.why}</p>
      <div className="metric-grid">
        <div><small>Delay</small><b>{fog.delay_min} min</b></div>
        <div><small>Feed age</small><b>{fog.stale_min} min</b></div>
        <div><small>Margin vs doubt</small><b>{fog.margin_min >= 0 ? "+" : ""}{fog.margin_min} / ±{fog.sigma_eff}</b></div>
        <div><small>Miss probability</small><b>{Math.round(fog.p_miss * 100)}%</b></div>
      </div>
      <div className="route-note"><strong>{run.walk_route?.route_summary || "Illustrative transfer route"}</strong>
        <span>{run.walk_route?.uses_step_free_only ? "Step-free route" : "Fastest route"} · {run.walk_route?.mu_buf_min} min buffer</span></div>
      <div className="jump-row"><button type="button" disabled={nextSent < 0} onClick={() => onCursor(nextSent)}>Next Sent</button>
        <button type="button" disabled={nextSuppressed < 0} onClick={() => onCursor(nextSuppressed)}>Next Suppressed</button></div>
    </section>
  );
}
