import React, { useMemo } from "react";

function clamp(value, min, max) { return Math.max(min, Math.min(max, value)); }

export function UncertaintyChart({ fogResults, naiveResults, cursor, cutoff, onCursor }) {
  const width = 760, height = 230, left = 58, right = 18, top = 18, bottom = 34;
  const innerWidth = width - left - right, innerHeight = height - top - bottom;
  const maxEta = Math.max(cutoff + 20, ...fogResults.map((item) => item.eta_high_min));
  const minEta = Math.min(cutoff - 20, ...fogResults.map((item) => item.eta_low_min));
  const x = (index) => left + (fogResults.length < 2 ? 0 : (index / (fogResults.length - 1)) * innerWidth);
  const yEta = (value) => top + ((maxEta - value) / (maxEta - minEta || 1)) * innerHeight;
  const yMiss = (value) => 610 - 100 - value * 100;
  const band = useMemo(() => fogResults.map((item, index) => ({
    low: yEta(item.eta_low_min), high: yEta(item.eta_high_min), x: x(index),
  })).map((point, index, all) => index === 0 ? "" : ` L${all[index - 1].x},${all[index - 1].low} L${point.x},${point.low}`).join("").trim(), [fogResults, minEta, maxEta]);
  const pathLow = fogResults.map((item, index) => `${index ? "L" : "M"}${x(index)},${yEta(item.eta_low_min)}`).join(" ");
  const pathHigh = [...fogResults].reverse().map((item, reverseIndex) => {
    const index = fogResults.length - 1 - reverseIndex;
    return `L${x(index)},${yEta(item.eta_high_min)}`;
  }).join(" ");
  const etaPath = fogResults.map((item, index) => `${index ? "L" : "M"}${x(index)},${yEta(item.eta_1_min)}`).join(" ");
  const missPath = fogResults.map((item, index) => `${index ? "L" : "M"}${x(index)},${510 - item.p_miss * 100}`).join(" ");
  const cutoffY = yEta(cutoff);
  return (
    <section className="chart-panel panel">
      <h2>Arrival uncertainty and miss probability</h2>
      <svg className="uncertainty-svg" viewBox="0 0 760 560" role="img" aria-label="Replay uncertainty chart">
        <rect x={left} y={top} width={innerWidth} height={innerHeight} rx="8" fill="#f7fafc"/>
        {fogResults.map((item, index) => item.feed_stale ? <rect key={index} x={x(index)-9} y={top} width="18" height={innerHeight} fill="#f59e0b" opacity=".12"/> : null)}
        <path d={`${pathLow} ${pathHigh} Z`} fill="#38bdf8" opacity=".22"/>
        <path d={etaPath} fill="none" stroke="#112a46" strokeWidth="3"/>
        <line x1={left} x2={width-right} y1={cutoffY} y2={cutoffY} stroke="#ef4444" strokeDasharray="7 5"/>
        <text x={width-right} y={Math.max(top+12, cutoffY-7)} textAnchor="end" fontSize="11" fill="#b91c1c">Train 2 departure</text>
        {fogResults.map((item, index) => {
          let fill = "#94a3b8";
          if (item.alert_sent) fill = item.state === "MISSED" ? "#e11d48" : "#f59e0b";
          if (item.decision?.startsWith("SUPPRESSED")) fill = "#fff";
          return <circle key={index} cx={x(index)} cy={yEta(item.eta_1_min)} r={index === cursor ? 7 : 4}
            fill={fill} stroke={item.decision?.startsWith("SUPPRESSED") ? "#10b981" : "#112a46"}
            strokeWidth="2" onClick={() => onCursor(index)} className="chart-dot"/>;
        })}
        <line x1={x(cursor)} x2={x(cursor)} y1={top} y2={510} stroke="#7c3aed" strokeDasharray="3 4"/>
        <rect x={left} y={410} width={innerWidth} height="100" rx="8" fill="#f7fafc"/>
        {[0,.35,.70,1].map((value) => { const yy = 510-value*100; return <g key={value}><line x1={left} x2={width-right} y1={yy} y2={yy} stroke="#cbd5e1" strokeDasharray={value ? "5 5" : ""}/><text x={left-8} y={yy+4} textAnchor="end" fontSize="10" fill="#64748b">{Math.round(value*100)}%</text></g>; })}
        <path d={missPath} fill="none" stroke="#2563eb" strokeWidth="3"/>
        {fogResults.map((item,index) => <text key={index} x={x(index)} y="530" textAnchor="middle" fontSize="9" fill="#64748b">{item.clock_label}</text>)}
        <text x={left} y="548" fontSize="11" fill="#64748b">Miss probability</text>
      </svg>
      <div className="chart-tooltip">Active poll: delay {fogResults[cursor]?.delay_min} min · stale {fogResults[cursor]?.stale_min} min · ±{fogResults[cursor]?.sigma_eff} min · P_miss {Math.round((fogResults[cursor]?.p_miss || 0)*100)}%</div>
    </section>
  );
}
