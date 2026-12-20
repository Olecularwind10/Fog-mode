import React from "react";

export function ScenarioControls({ scenarios, scenarioId, onScenario, profiles, profile, onProfile, playback, speed, onSpeed, source }) {
  const pollCount = playback.pollCount;
  return (
    <section className="replay-controls bento-tile w4" data-slot="k" data-bento-tile>
      <div className="replay-box-intro"><h2>Replay controls</h2><p>Choose a situation and traveller type, then play the updates one at a time.</p></div>
      <div className="replay-tabs" role="tablist" aria-label="Replay scenarios">
        {scenarios.map((scenario) => (
          <button key={scenario.scenario_id} type="button" role="tab" aria-selected={scenarioId === scenario.scenario_id}
            className={scenarioId === scenario.scenario_id ? "active" : ""} onClick={() => onScenario(scenario.scenario_id)}>
            {scenario.title}
          </button>
        ))}
      </div>
      <div className="replay-control-row">
        <div className="profile-chips" aria-label="Mobility profile">
          {profiles.map((item) => (
            <button key={item.id} type="button" className={profile === item.id ? "active" : ""}
              onClick={() => onProfile(item.id)}>{item.label}</button>
          ))}
        </div>
        <span className={"source-pill " + (source.live ? "live" : "mock")}>{source.simulation?"LOCAL SIMULATION":source.live ? "AWS REPLAY API" : source.fallback ? "LOCAL FALLBACK" : "LOCAL SNAPSHOT / MOCK"}</span>
      </div>
      <div className="playback-bar">
        <button type="button" onClick={playback.playing ? playback.pause : playback.play}>{playback.playing ? "Pause" : "Play"}</button>
        <button type="button" onClick={playback.stepBack} disabled={playback.cursor === 0}>Step -1</button>
        <button type="button" onClick={playback.stepForward} disabled={playback.cursor >= pollCount - 1}>Step +1</button>
        <button type="button" onClick={playback.reset}>Reset</button>
        <select aria-label="Playback speed" value={speed} onChange={(event) => onSpeed(Number(event.target.value))}>
          <option value={1200}>1x</option><option value={300}>4x</option><option value={120}>10x</option>
        </select>
        <label className="scrubber">Poll {playback.cursor + 1} / {pollCount}
          <input type="range" min="0" max={Math.max(0, pollCount - 1)} value={playback.cursor}
            onChange={(event) => playback.setCursor(Number(event.target.value))} />
        </label>
      </div>
    </section>
  );
}
