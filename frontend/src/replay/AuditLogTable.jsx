import React, { useMemo, useState } from "react";

export function AuditLogTable({ fogResults, naiveResults, cursor, onCursor }) {
  const [filter, setFilter] = useState("All");
  const rows = useMemo(() => fogResults.map((fog, index) => ({ fog, naive: naiveResults[index], index })).filter(({ fog }) => {
    if (filter === "Sent") return fog.alert_sent;
    if (filter === "Suppressed") return fog.decision?.startsWith("SUPPRESSED");
    if (filter === "Stale") return fog.stale_min > 0 || fog.feed_stale;
    return true;
  }), [filter, fogResults, naiveResults]);
  const download = () => {
    const blob = new Blob([JSON.stringify({ fogResults, naiveResults }, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url; link.download = "fog-mode-replay-audit.json"; link.click();
    URL.revokeObjectURL(url);
  };
  return (
    <section className="audit bento-tile w4" data-slot="k" data-bento-tile>
      <div className="audit-head"><h2>Replay update log</h2><button type="button" onClick={download}>Download audit JSON</button></div>
      <p className="box-explainer">Every check made during the replay. Select a row to inspect that moment above.</p>
      <div className="filter-pills">{["All","Sent","Suppressed","Stale"].map((item) => <button type="button" key={item}
        className={filter === item ? "active" : ""} onClick={() => setFilter(item)}>{item}</button>)}</div>
      <div className="audit-scroll"><table><thead><tr><th>Poll</th><th>Time</th><th>Delay</th><th>Stale</th><th>±σeff</th><th>P_miss</th><th>State</th><th>Decision</th><th>Naive</th></tr></thead>
        <tbody>{rows.map(({ fog, naive, index }) => <tr key={fog.poll_index} className={cursor === index ? "active" : ""}
          onClick={() => onCursor(index)}><td>{fog.poll_index}</td><td>{fog.clock_label}</td><td>{fog.delay_min}</td><td>{fog.stale_min}</td><td>{fog.sigma_eff}</td><td>{Math.round(fog.p_miss*100)}%</td><td>{fog.state}</td><td>{fog.decision}</td><td>{naive?.alert_state}</td></tr>)}</tbody></table></div>
    </section>
  );
}
