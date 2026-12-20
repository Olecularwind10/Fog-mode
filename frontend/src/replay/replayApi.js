import { fetchLokoTrainStatus, summarizeLokoStatus } from "./lokoApi";

const base = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "");
export const USE_MOCK = !base;

function normalizeReplayResult(result) {
  if (!result) return result;
  const fog_mode_results = (result.fog_mode_results || []).map((item) => ({
    ...item,
    uncertainty_band: Array.isArray(item.uncertainty_band)
      ? item.uncertainty_band
      : [item.eta_low_min, item.eta_high_min],
  }));
  return { ...result, fog_mode_results };
}

export async function fetchReplayLive(result, dates) {
  const statuses=await Promise.all([
    fetchLokoTrainStatus(result.train1_no,dates.first),fetchLokoTrainStatus(result.train2_no,dates.second)
  ]);
  for(const status of statuses)if(!status||status.error||status.success===false)
    throw new Error(status?.error||'Live train status is unavailable for the selected start date.');
  return {leg1:summarizeLokoStatus(statuses[0],result.station_code),
    leg2:summarizeLokoStatus(statuses[1],result.station_code)};
}

export async function runReplay({ scenarioId, profile, platformOverride = null, extraStale=false, familiar = true, sensitivity = "balanced" }) {
  if(platformOverride||extraStale) {
    const [{replaySnapshots},{default:variants}]=await Promise.all([
      import('./mockReplayData'),import('./replayVariants.json')
    ]);
    const base=replaySnapshots[scenarioId]?.[profile];
    const variant=variants[scenarioId]?.[profile]?.[platformOverride&&extraStale?'both':platformOverride?'platform':'dropout'];
    if(!base||!variant)throw new Error('No local simulation is available for this selection.');
    return normalizeReplayResult({...base,...variant,localSimulation:true});
  }
  if (!USE_MOCK) {
    try {
      const response = await fetch(`${base}/replay/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: AbortSignal.timeout(10000),
        body: JSON.stringify({
          scenario_id: scenarioId, profile, platform_override: platformOverride, familiar, sensitivity,
        }),
      });
      if (!response.ok) throw new Error(`Replay API returned ${response.status}`);
      const result = await response.json();
      const first = result.fog_mode_results?.[0];
      if (!result.station_code || !Number.isFinite(first?.eta_1_min) || !first?.state) {
        throw new Error("Replay API returned an incompatible trace.");
      }
      return normalizeReplayResult(result);
    } catch (error) {
      const {replaySnapshots} = await import("./mockReplayData");
      const snapshot = replaySnapshots[scenarioId]?.[profile];
      if (!snapshot) throw error;
      return normalizeReplayResult({...snapshot, sourceFallback: true});
    }
  }

  const { replaySnapshots } = await import("./mockReplayData");
  const result = replaySnapshots[scenarioId]?.[profile];
  if (!result) throw new Error(`No local snapshot for ${scenarioId} / ${profile}`);
  return normalizeReplayResult(result);
}
