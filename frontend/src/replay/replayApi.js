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

async function attachLokoStatus(result) {
  if (!result?.train1_no) return result;
  try {
    const [leg1Status, leg2Status] = await Promise.all([
      fetchLokoTrainStatus(result.train1_no),
      fetchLokoTrainStatus(result.train2_no),
    ]);
    return {
      ...result,
      loko_live: {
        leg1: summarizeLokoStatus(leg1Status, result.station_code),
        leg2: summarizeLokoStatus(leg2Status, result.station_code),
        base_url: "https://lokox.devh.in",
        fetchedAt: new Date().toISOString(),
      },
    };
  } catch (error) {
    return {
      ...result,
      loko_live: {
        unavailable: true,
        reason: error.message,
        base_url: "https://lokox.devh.in",
        fetchedAt: new Date().toISOString(),
      },
    };
  }
}

export async function runReplay({ scenarioId, profile, platformOverride = null, familiar = true, sensitivity = "balanced" }) {
  if (!USE_MOCK) {
    const response = await fetch(`${base}/replay/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scenario_id: scenarioId,
        profile,
        platform_override: platformOverride,
        familiar,
        sensitivity,
      }),
    });
    if (!response.ok) throw new Error(`Replay API unavailable (${response.status})`);
    return attachLokoStatus(normalizeReplayResult(await response.json()));
  }

  const { replaySnapshots } = await import("./mockReplayData");
  const result = replaySnapshots[scenarioId]?.[profile];
  if (!result) throw new Error(`No local snapshot for ${scenarioId} / ${profile}`);
  return attachLokoStatus(normalizeReplayResult(result));
}
