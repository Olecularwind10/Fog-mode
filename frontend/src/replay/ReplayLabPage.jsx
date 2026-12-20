import React, { useEffect, useState } from "react";
import { runReplay, USE_MOCK } from "./replayApi";
import { usePlayback } from "./usePlayback";
import { ScenarioControls } from "./ScenarioControls";
import { ProofOfSilenceCounters } from "./ProofOfSilenceCounters";
import { UncertaintyChart } from "./UncertaintyChart";
import { WhyInspector } from "./WhyInspector";
import { AuditLogTable } from "./AuditLogTable";
import { FallbackPreviewCard } from "./FallbackPreviewCard";
import { StationMapBridge } from "./StationMapBridge";
import "./replay.css";

const PROFILES = [
  { id: "solo", label: "Solo / light bag" },
  { id: "heavy_luggage", label: "Heavy luggage" },
  { id: "senior", label: "Senior / slow pace" },
  { id: "lift_only", label: "Lift-only" },
];

const SCENARIOS = [
  { scenario_id: "dense_fog_dropout", title: "Dense Fog + 30-Min Signal Dropout" },
  { scenario_id: "noisy_flapping", title: "Noisy Flapping Signal (±6 min)" },
  { scenario_id: "false_alarm_recovery", title: "False Alarm Recovery" },
  { scenario_id: "confirmed_miss", title: "Confirmed Miss + Ranked Backups" },
];

export function ReplayLabPage() {
  const firstScenario = "dense_fog_dropout";
  const [scenarioId, setScenarioId] = useState(firstScenario);
  const [profile, setProfile] = useState("solo");
  const [run, setRun] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    runReplay({ scenarioId, profile })
      .then((result) => { if (active) setRun(result); })
      .catch((cause) => { if (active) setError(cause.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [scenarioId, profile, retry]);

  const fogResults = run?.fog_mode_results || [];
  const naiveResults = run?.naive_results || [];
  const playbackBase = usePlayback(fogResults.length);
  const playback = { ...playbackBase, pollCount: fogResults.length };
  playback.setSpeed = playbackBase.setSpeed;
  const [speed, setSpeed] = useState(1200);
  const [platformOverride, setPlatformOverride] = useState(null);
  const [extraStale, setExtraStale] = useState(0);

  useEffect(() => {
    playbackBase.setCursor(0);
  }, [scenarioId, profile]);

  useEffect(() => {
    playbackBase.speed = speed;
  }, [speed]);

  const loadOptions = (value) => {
    setScenarioId(value);
  };

  return (
    <section className="replay-page">
      <header className="replay-heading">
        <div><div className="eyebrow">DECISION LAB</div><h1>Replay lab</h1><p>Compare the naive fixed-buffer rule with Fog Mode across verified P1 traces.</p></div>
      </header>
      <div className="bento-grid replay-layout">
        <ScenarioControls
          scenarios={SCENARIOS}
          scenarioId={scenarioId}
          onScenario={loadOptions}
          profiles={PROFILES}
          profile={profile}
          onProfile={setProfile}
          playback={{ ...playback, cursor: playbackBase.cursor, stepBack: playbackBase.stepBack, stepForward: playbackBase.stepForward, reset: playbackBase.reset, play: playbackBase.play, pause: playbackBase.pause, playing: playbackBase.playing }}
          speed={speed}
          onSpeed={(value) => { setSpeed(value); playbackBase.setSpeed(value); }}
          source={{ live: !USE_MOCK }}
        />
      {loading && <section className="replay-state bento-tile w2" data-slot="n" data-bento-tile><div className="skeleton"/>Loading replay…</section>}
      {!loading && error && <section className="replay-state bento-tile w2" data-slot="b" data-bento-tile><b>Replay unavailable</b><p>{error}</p><button type="button" onClick={() => setRetry((value) => value + 1)}>Retry</button></section>}
      {!loading && !error && run && <>
        {run.loko_live && (
          <section className={"loko-live bento-tile w2 " + (run.loko_live.unavailable ? "unavailable" : "")}
            data-slot="a" data-bento-tile>
            <div>
              <b>Live train feed</b>
              {run.loko_live.unavailable ? (
                <span>{run.loko_live.reason}</span>
              ) : (
                <span>
                  Leg 1: {run.loko_live.leg1.runningStatus} · {run.loko_live.leg1.delayMin} min delay
                  {run.loko_live.leg1.platform ? ` · PF ${run.loko_live.leg1.platform}` : ""}
                  {" | "}Leg 2: {run.loko_live.leg2.runningStatus} · {run.loko_live.leg2.delayMin} min delay
                  {run.loko_live.leg2.platform ? ` · PF ${run.loko_live.leg2.platform}` : ""}
                </span>
              )}
            </div>
            <a href="https://loko.devh.in/docs" target="_blank" rel="noreferrer">API docs</a>
          </section>
        )}
        <div className="chaos-strip bento-tile w2" data-slot="d" data-bento-tile>
          <span>Chaos controls</span>
          <button type="button" onClick={() => setExtraStale((value) => value ? 0 : 15)}>{extraStale ? "Clear +" : "Drop GPS feed +15m"}</button>
          <button type="button" onClick={() => setPlatformOverride((value) => value ? null : (run.station_code === "CNB" ? "8" : run.station_code === "PRYJ" ? "9" : "12"))}>
            {platformOverride ? "Clear platform change" : "Simulate platform change"}
          </button>
          {(extraStale > 0 || platformOverride) && <small>Controls are indicators in mock mode; live mode requires a /replay/run platform parameter.</small>}
        </div>
        <ProofOfSilenceCounters run={run} naiveResults={naiveResults} fogResults={fogResults} cursor={playbackBase.cursor}/>
        <UncertaintyChart fogResults={fogResults} naiveResults={naiveResults} cursor={playbackBase.cursor}
          cutoff={run.fog_mode_results?.[0]?.cutoff_min || 0}
          onCursor={playbackBase.setCursor}/>
        <WhyInspector run={run} fogResults={fogResults} naiveResults={naiveResults} cursor={playbackBase.cursor} onCursor={playbackBase.setCursor}/>
        <FallbackPreviewCard fallbacks={run.fallbacks}/>
        <StationMapBridge run={run} stationCode={run.station_code} profile={profile}/>
        <AuditLogTable fogResults={fogResults} naiveResults={naiveResults} cursor={playbackBase.cursor} onCursor={playbackBase.setCursor}/>
      </>}
      </div>
    </section>
  );
}

export default ReplayLabPage;
