import React from "react";

export function ProofOfSilenceCounters({ run, naiveResults, fogResults, cursor }) {
  if (!run) return null;
  const naiveSlice = naiveResults.slice(0, cursor + 1);
  const fogSlice = fogResults.slice(0, cursor + 1);
  const naiveAlerts = naiveSlice.filter((item) => item.alert_sent).length;
  const naiveFlips = new Set(naiveSlice.map((item) => item.alert_state)).size > 1
    ? Math.max(0, naiveSlice.reduce((count, item, index) => index > 0 && item.alert_state !== naiveSlice[index - 1].alert_state ? count + 1 : count, 0))
    : 0;
  const fogSent = fogSlice.filter((item) => item.alert_sent).length;
  const suppressed = fogSlice.filter((item) => item.decision?.startsWith("SUPPRESSED")).length;
  const current = fogResults[cursor];
  return (
    <div className="proof-grid">
      <section className="proof-card naive bento-tile w2" data-slot="n" data-bento-tile>
        <div className="proof-heading"><h3>Naive fixed-buffer rule</h3><p>A simple rule that warns from a fixed time gap.</p></div>
        <div className="proof-metrics"><div><span>Alerts sent</span><b>{naiveAlerts}</b></div><div><span>Alert changes</span><b>{naiveFlips}</b></div></div>
        {current?.stale_min > 0 && <p className="blindspot">No fresh report · frozen ping treated as safe — blind to fog gap.</p>}
      </section>
      <section className="proof-card fog bento-tile w2" data-slot="a" data-bento-tile>
        <div className="proof-heading"><h3>Fog Mode</h3><p>Fog Mode checks how old the train report is, how uncertain the arrival estimate is, and how likely you are to miss the connection before it decides to alert you.</p></div>
        <div className="proof-metrics"><div><span>Actionable alerts</span><b>{fogSent}</b></div><div><span>Alerts held back</span><b>{suppressed}</b></div></div>
        <div className="proof-badges"><span className={"state " + (current?.state || "WATCHING").toLowerCase()}>{current?.state || "WATCHING"}</span>
          {current?.feed_stale && <span className="stale pulse">FEED_STALE</span>}</div>
      </section>
    </div>
  );
}
