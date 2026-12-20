import React, { useEffect, useRef, useState } from "react";
import { runReplay, fetchReplayLive, USE_MOCK } from "./replayApi";
import {istDate} from './lokoApi';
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

export function ReplayLabPage({journeyMap=null}) {
  const firstScenario = "dense_fog_dropout";
  const [scenarioId, setScenarioId] = useState(firstScenario);
  const [profile, setProfile] = useState("solo");
  const [mapSource,setMapSource]=useState('journey');
  const [run, setRun] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [platformOverride, setPlatformOverride] = useState(null);
  const [extraStale, setExtraStale] = useState(0);
  const [liveFeed,setLiveFeed]=useState({});
  const [liveDates,setLiveDates]=useState(()=>({first:istDate(),second:istDate()}));
  const liveRequest=useRef(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    liveRequest.current++;
    setLiveFeed({});
    runReplay({ scenarioId, profile, platformOverride, extraStale: Boolean(extraStale) })
      .then((result) => { if (active) setRun(result); })
      .catch((cause) => { if (active) setError(cause.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [scenarioId, profile, retry, platformOverride, extraStale]);

  const fogResults = run?.fog_mode_results || [];
  const naiveResults = run?.naive_results || [];
  const playbackBase = usePlayback(fogResults.length);
  const playback = { ...playbackBase, pollCount: fogResults.length };
  playback.setSpeed = playbackBase.setSpeed;
  const [speed, setSpeed] = useState(1200);
  async function checkLive() {
    const request=++liveRequest.current;
    setLiveFeed({loading:true});
    try {
      const data=await fetchReplayLive(run,liveDates);
      if(request===liveRequest.current)setLiveFeed({data});
    } catch(error) {
      if(request===liveRequest.current)setLiveFeed({error:error.message||'Live status unavailable.'});
    }
  }

  useEffect(() => {
    playbackBase.setCursor(0);
  }, [scenarioId, profile, platformOverride, extraStale]);

  const loadOptions = (value) => {
    setScenarioId(value);
    setMapSource('scenario');
    setPlatformOverride(null);
    setExtraStale(0);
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
          source={{ live: !USE_MOCK&&!run?.sourceFallback&&!platformOverride&&!extraStale, simulation:Boolean(platformOverride||extraStale), fallback:Boolean(run?.sourceFallback) }}
        />
      {loading && <section className="replay-state bento-tile w2" data-slot="n" data-bento-tile><div className="skeleton"/>Loading replay…</section>}
      {!loading && error && <section className="replay-state bento-tile w2" data-slot="b" data-bento-tile><b>Replay unavailable</b><p>{error}</p><button type="button" onClick={() => setRetry((value) => value + 1)}>Retry</button></section>}
      {!loading && !error && run && <>
        {run.sourceFallback&&<p className="replay-source-warning" role="status">The replay API was unavailable or returned an incompatible trace. Showing the local snapshot.</p>}
        {run.train1_no&&run.train2_no&&<section className="live-context bento-tile w2" data-slot="a" data-bento-tile>
          <b>Live train context</b><small>Check each train’s origin date for current status. Replay calculations remain separate.</small>
          <div className="live-context-dates">{['first','second'].map((leg,index)=><label key={leg}>
            Train {index+1} start date<input type="date" value={liveDates[leg]} onChange={e=>{
              liveRequest.current++;setLiveFeed({});setLiveDates(d=>({...d,[leg]:e.target.value}));
            }}/></label>)}</div>
          <button type="button" disabled={liveFeed.loading||!liveDates.first||!liveDates.second} onClick={checkLive}>
            {liveFeed.loading?'Checking…':'Check live status'}</button>
          {liveFeed.error&&<small role="status">{liveFeed.error}</small>}
          {liveFeed.data&&<small>Leg 1 · {liveFeed.data.leg1.runningStatus} · {liveFeed.data.leg1.delayMin} min delay<br/>
            Leg 2 · {liveFeed.data.leg2.runningStatus} · {liveFeed.data.leg2.delayMin} min delay</small>}
        </section>}
        <div className="chaos-strip bento-tile w2" data-slot="d" data-bento-tile>
          <span>Chaos controls</span>
          <button type="button" onClick={() => {setExtraStale(value=>value?0:15);setMapSource('scenario')}}>{extraStale ? "Clear dropout" : "Simulate feed dropout"}</button>
          <button type="button" onClick={() => {setPlatformOverride(value=>value?null:(run.station_code === "CNB" ? "8" : run.station_code === "PRYJ" ? "9" : "12"));setMapSource('scenario')}}>
            {platformOverride ? "Clear platform change" : "Simulate platform change"}
          </button>
          {(extraStale > 0 || platformOverride) && <small>Showing a local simulation generated by the Python engine.</small>}
        </div>
        <ProofOfSilenceCounters run={run} naiveResults={naiveResults} fogResults={fogResults} cursor={playbackBase.cursor}/>
        <UncertaintyChart fogResults={fogResults} naiveResults={naiveResults} cursor={playbackBase.cursor}
          cutoff={run.fog_mode_results?.[0]?.sched_dep_2_min ?? 0}
          onCursor={playbackBase.setCursor}/>
        <WhyInspector run={run} fogResults={fogResults} naiveResults={naiveResults} cursor={playbackBase.cursor} onCursor={playbackBase.setCursor}/>
        <FallbackPreviewCard fallbacks={run.fallbacks}/>
      </>}
      </div>
      {!loading&&!error&&run&&<div className="replay-details">
        <StationMapBridge run={run} stationCode={run.station_code} profile={profile}
          journeyMap={journeyMap} mapSource={mapSource} onMapSourceChange={setMapSource}/>
        <AuditLogTable fogResults={fogResults} naiveResults={naiveResults} cursor={playbackBase.cursor} onCursor={playbackBase.setCursor}/>
      </div>}
    </section>
  );
}

export default ReplayLabPage;
