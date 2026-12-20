import React from "react";
import {
  Area, CartesianGrid, ComposedChart, Line, ReferenceArea, ReferenceLine,
  ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis,
} from "recharts";

function selectChartPoll(state,onCursor) {
  const value=state?.activeTooltipIndex??state?.activeLabel;
  if(value!==null&&value!==undefined&&value!==''&&Number.isInteger(Number(value)))onCursor(Number(value));
}

function DarkTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  const row = payload.find((item) => item.payload)?.payload;
  return (
    <div className="chart-tooltip dark-tooltip">
      <b>{row?.clock_label || label}</b>
      {row && <>
        <span>ETA: {row.eta_1_min} min</span>
        <span>Band: {row.uncertainty_band?.[0]}–{row.uncertainty_band?.[1]} min</span>
        <span>P_miss: {Math.round((row.p_miss || 0) * 100)}%</span>
        <span>Stale: {row.stale_min || 0} min</span>
      </>}
    </div>
  );
}

function MarkerShape(props) {
  const { cx, cy, payload } = props;
  if (payload?.decision?.startsWith("SUPPRESSED")) {
    return <circle cx={cx} cy={cy} r={5} fill="#ffffff" stroke="#10b981" strokeWidth={3}/>;
  }
  if (payload?.alert_sent) {
    return <circle cx={cx} cy={cy} r={5} fill={payload.state === "MISSED" ? "#e11d48" : "#f59e0b"} stroke="#112a46" strokeWidth={2}/>;
  }
  return <circle cx={cx} cy={cy} r={4} fill="#94a3b8" stroke="#112a46" strokeWidth={1}/>;
}

export function UncertaintyChart({ fogResults, cursor, cutoff, onCursor }) {
  if (!fogResults?.length) {
    return <section className="chart-panel bento-tile w2 h2" data-slot="d" data-bento-tile><h2>Arrival uncertainty and miss probability</h2><p className="chart-empty">No replay polls available.</p></section>;
  }

  const data = fogResults.map((item, index) => ({
    ...item,
    pollIndex: index,
    uncertainty_band: item.uncertainty_band || [item.eta_low_min, item.eta_high_min],
    eta_live_min: item.feed_stale ? null : item.eta_1_min,
    eta_stale_min: item.feed_stale ? item.eta_1_min : null,
  }));
  const sent = data.filter((item) => item.alert_sent);
  const suppressed = data.filter((item) => item.decision?.startsWith("SUPPRESSED"));
  const noAction = data.filter((item) => !item.alert_sent && !item.decision?.startsWith("SUPPRESSED"));
  const thresholds = data[0]?.thresholds || {};
  const atRiskEnter = thresholds.at_risk_enter ?? 0.35;
  const criticalEnter = thresholds.critical_enter ?? 0.70;
  const staleRanges = [];
  for (let index = 0; index < data.length;) {
    if (!data[index].feed_stale) { index += 1; continue; }
    const start = index;
    while (index + 1 < data.length && data[index + 1].feed_stale) index += 1;
    staleRanges.push([start, index]);
    index += 1;
  }

  const etaValues = data.flatMap((item) => [item.eta_low_min, item.eta_high_min, cutoff]);
  const etaDomain = [
    Math.floor(Math.min(...etaValues) - 10),
    Math.ceil(Math.max(...etaValues) + 10),
  ];

  return (
    <section className="chart-panel bento-tile w2 h2" data-slot="d" data-bento-tile>
      <div className="replay-box-intro"><h2>Arrival outlook</h2><p>See how the arrival estimate and chance of missing the connection change over time. Shaded areas mark uncertainty.</p></div>
      <div className="chart-scroll" role="img" aria-label="Replay uncertainty and P_miss chart">
        <div className="uncertainty-chart">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data} syncId="fog-replay" margin={{ top: 18, right: 12, left: 0, bottom: 8 }}
              onClick={(state) => {
                selectChartPoll(state,onCursor);
              }}>
              <CartesianGrid stroke="var(--hair)" strokeDasharray="4 4"/>
              <XAxis dataKey="pollIndex" type="number" domain={[0, Math.max(0, data.length - 1)]} allowDecimals={false}
                tickFormatter={(index) => data[index]?.clock_label || ""} tick={{ fill: "var(--muted)", fontSize: 10 }}/>
              <YAxis yAxisId="eta" domain={etaDomain} tick={{ fill: "var(--muted)", fontSize: 10 }} label={{ value: "ETA (min)", angle: -90, position: "insideLeft", fill: "var(--muted)", fontSize: 10 }}/>
              <Tooltip content={<DarkTooltip/>} cursor={{ stroke: "var(--chart)", strokeDasharray: "3 4" }}/>
              {staleRanges.map(([start, end]) => (
                <ReferenceArea key={`${start}-${end}`} yAxisId="eta" x1={start} x2={end} fill="var(--b)" fillOpacity={0.16} label={start === end ? "GPS dropout" : undefined}/>
              ))}
              <ReferenceLine yAxisId="eta" y={cutoff} stroke="var(--e)" strokeDasharray="7 5" label={{ value: "Train 2 departure", fill: "var(--e-ink)", fontSize: 10, position: "insideTopRight" }}/>
              <Area yAxisId="eta" type="monotone" dataKey="uncertainty_band" stroke="var(--chart)" fill="var(--chart)" fillOpacity={0.16} isAnimationActive={false}/>
              <Line yAxisId="eta" type="monotone" dataKey="eta_live_min" name="Live ETA" stroke="var(--chart)" strokeWidth={3} connectNulls={false} dot={false} isAnimationActive={false}/>
              <Line yAxisId="eta" type="monotone" dataKey="eta_stale_min" name="Stale ETA" stroke="var(--b-ink)" strokeWidth={3} strokeDasharray="5 5" connectNulls={false} dot={false} isAnimationActive={false}/>
              <Scatter yAxisId="eta" data={sent} dataKey="eta_1_min" shape={<MarkerShape/>} onClick={(item) => onCursor(item?.payload?.pollIndex ?? item?.pollIndex ?? 0)} isAnimationActive={false}/>
              <Scatter yAxisId="eta" data={suppressed} dataKey="eta_1_min" shape={<MarkerShape/>} onClick={(item) => onCursor(item?.payload?.pollIndex ?? item?.pollIndex ?? 0)} isAnimationActive={false}/>
              <Scatter yAxisId="eta" data={noAction} dataKey="eta_1_min" shape={<MarkerShape/>} onClick={(item) => onCursor(item?.payload?.pollIndex ?? item?.pollIndex ?? 0)} isAnimationActive={false}/>
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <div className="miss-chart">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data} syncId="fog-replay" margin={{ top: 8, right: 12, left: 0, bottom: 18 }}
              onClick={(state) => {
                selectChartPoll(state,onCursor);
              }}>
              <CartesianGrid stroke="var(--hair)" strokeDasharray="4 4"/>
              <XAxis dataKey="pollIndex" type="number" domain={[0, Math.max(0, data.length - 1)]} allowDecimals={false}
                tickFormatter={(index) => data[index]?.clock_label || ""} tick={{ fill: "var(--muted)", fontSize: 10 }}/>
              <YAxis domain={[0, 1]} tickFormatter={(value) => `${Math.round(value * 100)}%`} tick={{ fill: "var(--muted)", fontSize: 10 }}/>
              <Tooltip content={<DarkTooltip/>}/>
              <ReferenceLine y={atRiskEnter} stroke="var(--b-ink)" strokeDasharray="5 5" label={{ value: "AT_RISK", fill: "var(--b-ink)", fontSize: 10, position: "insideTopLeft" }}/>
              <ReferenceLine y={criticalEnter} stroke="var(--e-ink)" strokeDasharray="5 5" label={{ value: "CRITICAL", fill: "var(--e-ink)", fontSize: 10, position: "insideTopLeft" }}/>
              <Line type="monotone" dataKey="p_miss" stroke="var(--chart)" strokeWidth={3} dot={{ r: 3, fill: "var(--chart)" }} activeDot={{ r: 6 }} isAnimationActive={false}/>
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>
      <div className="chart-tooltip">
        Active poll: delay {data[cursor]?.delay_min} min · stale {data[cursor]?.stale_min} min · ±{data[cursor]?.sigma_eff} min · P_miss {Math.round((data[cursor]?.p_miss || 0) * 100)}%
      </div>
    </section>
  );
}
