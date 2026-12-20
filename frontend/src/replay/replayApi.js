import { fetchLokoTrainStatus, summarizeLokoStatus } from "./lokoApi";

const base = import.meta.env.VITE_API_BASE_URL?.replace(/\/$/, "");
export const USE_MOCK = !base;

const IST_OFFSET_SEC = 5.5 * 3600;
const BACKEND_SCENARIO_MAP = {
  dense_fog_dropout: "fog_dropout",
};

function epochToIstTime(epoch) {
  if (!Number.isFinite(epoch)) return "";
  const totalMin = Math.floor((((epoch + IST_OFFSET_SEC) % 86400) + 86400) % 86400 / 60);
  const h = String(Math.floor(totalMin / 60)).padStart(2, "0");
  const m = String(totalMin % 60).padStart(2, "0");
  return `${h}:${m}`;
}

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

function isLegacyShape(result) {
  const first = result?.fog_mode_results?.[0];
  return Boolean(result?.station_code && Number.isFinite(first?.eta_1_min) && first?.state);
}

function isLiveBackendShape(result) {
  const first = result?.fog_mode_results?.[0];
  return Boolean(
    result?.walk_route?.station_code &&
      Array.isArray(result?.fog_mode_results) &&
      result.fog_mode_results.length > 0 &&
      first?.alert_state &&
      Number.isFinite(first?.expected_arr_epoch)
  );
}

function adaptLiveReplay(result, scenarioId, profile, snapshot) {
  const schedArrEpoch =
    result.scheduled_arr_epoch ?? result.fog_mode_results[0]?.updated_trip_state?.scheduled_arr_epoch;
  const leg2DepEpoch =
    result.leg2_dep_epoch ?? result.fog_mode_results[0]?.updated_trip_state?.leg2_dep_epoch;
  const refEpoch = Number.isFinite(schedArrEpoch)
    ? schedArrEpoch
    : result.fog_mode_results[0].expected_arr_epoch;
  const istDayStart = Math.floor((refEpoch + IST_OFFSET_SEC) / 86400) * 86400 - IST_OFFSET_SEC;
  const toMin = (epoch) => (Number.isFinite(epoch) ? +((epoch - istDayStart) / 60).toFixed(2) : null);

  const schedDep2Min = toMin(leg2DepEpoch);
  const schedArr1Min = toMin(schedArrEpoch);

  const fog_mode_results = result.fog_mode_results.map((item, index) => {
    const pings = item.updated_trip_state?.confirmed_pings;
    const lastPing = Array.isArray(pings) && pings.length ? pings[pings.length - 1] : null;
    const eta1 = toMin(item.expected_arr_epoch);
    const sigma = Number.isFinite(item.sigma_eff) ? item.sigma_eff : 0;
    const etaLow = Number.isFinite(eta1) ? +(eta1 - sigma).toFixed(2) : null;
    const etaHigh = Number.isFinite(eta1) ? +(eta1 + sigma).toFixed(2) : null;
    const state = item.state || item.alert_state;
    const alertFired = item.alert_fired ?? item.decision === "SENT";
    return {
      ...item,
      tick: item.tick ?? index,
      state,
      alert_fired: alertFired,
      eta_1_min: eta1,
      eta_low_min: etaLow,
      eta_high_min: etaHigh,
      uncertainty_band: [etaLow, etaHigh],
      sched_arr_1_min: schedArr1Min,
      sched_dep_2_min: schedDep2Min,
      observed_at_min: toMin(lastPing?.observed_at_epoch),
      delay_min: lastPing?.delay_min ?? null,
      feed_status: lastPing?.feed_status ?? (item.feed_stale ? "stale" : "live"),
      platform: lastPing?.platform ?? result.walk_route?.from_pf,
      stale_min: item.stale_min ?? item.staleness_min ?? 0,
    };
  });

  const naive_results = (result.naive_results || []).map((item, index) => ({
    ...item,
    tick: item.tick ?? index,
    state: item.state || item.alert_state,
    alert_fired: item.alert_fired ?? item.decision === "SENT",
  }));

  const fallbacks = (result.fallbacks || []).map((item) => ({
    ...item,
    dep_time: item.dep_time || epochToIstTime(item.dep_epoch),
    catch_prob: item.catch_prob ?? item.catch_probability,
  }));

  const backendRoute = result.walk_route || {};
  const snapshotRoute =
    snapshot?.walk_route?.station_code === backendRoute.station_code ? snapshot.walk_route : null;
  const hasSvgCoords =
    Array.isArray(backendRoute.nodes) &&
    backendRoute.nodes.length > 0 &&
    backendRoute.nodes.every((n) => Number.isFinite(n?.x) && Number.isFinite(n?.y));

  const walk_route = hasSvgCoords
    ? {
        ...backendRoute,
        station_name: backendRoute.station_name || snapshotRoute?.station_name,
        svg_viewbox: backendRoute.svg_viewbox || snapshotRoute?.svg_viewbox,
      }
    : {
        ...(snapshotRoute || {}),
        ...backendRoute,
        station_name: backendRoute.station_name || snapshotRoute?.station_name,
        schematic_note: backendRoute.layout_note || snapshotRoute?.schematic_note,
        svg_viewbox: backendRoute.svg_viewbox || snapshotRoute?.svg_viewbox,
        nodes: snapshotRoute?.nodes || backendRoute.nodes || [],
        edges: snapshotRoute?.edges || backendRoute.edges || [],
        shortest_path_ids: snapshotRoute?.shortest_path_ids || backendRoute.shortest_path_ids || [],
        shortest_path_edges: snapshotRoute?.shortest_path_edges || backendRoute.shortest_path_edges || [],
      };

  const sameStation = snapshot?.station_code === backendRoute.station_code;
  return {
    ...(sameStation
      ? {
          subtitle: snapshot.subtitle,
          train1_no: snapshot.train1_no,
          train1_name: snapshot.train1_name,
          train2_no: snapshot.train2_no,
          train2_name: snapshot.train2_name,
          fog_level: snapshot.fog_level,
        }
      : {}),
    ...result,
    scenario_id: scenarioId,
    station_code: backendRoute.station_code,
    from_pf: backendRoute.from_pf,
    to_pf: backendRoute.to_pf,
    profile: backendRoute.profile || profile,
    walk_route,
    fallbacks,
    naive_results,
    fog_mode_results,
    sourceFallback: false,
  };
}

export async function fetchReplayLive(result, dates) {
  const statuses = await Promise.all([
    fetchLokoTrainStatus(result.train1_no, dates.first),
    fetchLokoTrainStatus(result.train2_no, dates.second),
  ]);
  for (const status of statuses) {
    if (!status || status.error || status.success === false) {
      throw new Error(status?.error || "Live train status is unavailable for the selected start date.");
    }
  }
  return {
    leg1: summarizeLokoStatus(statuses[0], result.station_code),
    leg2: summarizeLokoStatus(statuses[1], result.station_code),
  };
}

export async function runReplay({
  scenarioId,
  profile,
  platformOverride = null,
  extraStale = false,
  familiar = true,
  sensitivity = "balanced",
}) {
  if (platformOverride || extraStale) {
    const [{ replaySnapshots }, { default: variants }] = await Promise.all([
      import("./mockReplayData"),
      import("./replayVariants.json"),
    ]);
    const snapshot = replaySnapshots[scenarioId]?.[profile];
    const variant =
      variants[scenarioId]?.[profile]?.[
        platformOverride && extraStale ? "both" : platformOverride ? "platform" : "dropout"
      ];
    if (!snapshot || !variant) throw new Error("No local simulation is available for this selection.");
    return normalizeReplayResult({ ...snapshot, ...variant, localSimulation: true });
  }

  if (!USE_MOCK) {
    try {
      const backendScenarioId = BACKEND_SCENARIO_MAP[scenarioId] ?? scenarioId;
      const response = await fetch(`${base}/replay/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: AbortSignal.timeout(10000),
        body: JSON.stringify({
          scenario_id: backendScenarioId,
          profile,
          platform_override: platformOverride,
          familiar,
          sensitivity,
        }),
      });
      if (!response.ok) throw new Error(`Replay API returned ${response.status}`);
      const result = await response.json();
      if (isLegacyShape(result)) {
        return normalizeReplayResult(result);
      }
      if (isLiveBackendShape(result)) {
        const { replaySnapshots } = await import("./mockReplayData");
        const snapshot = replaySnapshots[scenarioId]?.[profile];
        return normalizeReplayResult(adaptLiveReplay(result, scenarioId, profile, snapshot));
      }
      throw new Error("Replay API returned an incompatible trace.");
    } catch (error) {
      console.warn("Replay API fallback:", error);
      const { replaySnapshots } = await import("./mockReplayData");
      const snapshot = replaySnapshots[scenarioId]?.[profile];
      if (!snapshot) throw error;
      return normalizeReplayResult({ ...snapshot, sourceFallback: true });
    }
  }

  const { replaySnapshots } = await import("./mockReplayData");
  const result = replaySnapshots[scenarioId]?.[profile];
  if (!result) throw new Error(`No local snapshot for ${scenarioId} / ${profile}`);
  return normalizeReplayResult(result);
}
