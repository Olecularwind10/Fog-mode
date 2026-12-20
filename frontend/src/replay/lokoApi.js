import {
  getOfflineStationSchedule,
  searchOfflineStations,
  searchOfflineTrains,
} from './offlineTimetable.js';

export const LOKO_BASE_URL = "https://lokox.devh.in";

const inFlight = new Map();
const cache = new Map();

async function request(path, options = {}, cacheMs = 60_000) {
  const key = `${options.method || "GET"}:${path}:${options.body || ""}`;
  const cached = cache.get(key);
  if (cached && Date.now() - cached.at < cacheMs) return cached.value;

  if (inFlight.has(key)) return inFlight.get(key);

  const controller = new AbortController();
  const timeout = globalThis.setTimeout(() => controller.abort(), 8000);
  const promise = fetch(`${LOKO_BASE_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
    signal: controller.signal,
  }).then(async (response) => {
    if (!response.ok) throw new Error(`Live data unavailable (${response.status})`);
    return response.json();
  }).finally(() => globalThis.clearTimeout(timeout));

  inFlight.set(key, promise);
  try {
    const value = await promise;
    if (!value?.error && value?.success !== false) cache.set(key, { at: Date.now(), value });
    return value;
  } finally {
    inFlight.delete(key);
  }
}

export function istDate(offsetDays = 0) {
  const date = new Date(Date.now() + offsetDays * 24 * 60 * 60_000);
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(date);
  const values = Object.fromEntries(parts.map(({ type, value }) => [type, value]));
  return `${values.year}-${values.month}-${values.day}`;
}

export async function searchStations(query) {
  try {
    const result = await request(`/api/v1/search/station?q=${encodeURIComponent(query)}`, {}, 300_000);
    if (result?.error || result?.success === false) throw new Error(result.error || 'Station search failed.');
    return result;
  } catch (error) {
    try {
      return await searchOfflineStations(query);
    } catch (offlineError) {
      throw new Error(`Station search unavailable: ${error.message} Offline timetable: ${offlineError.message}`);
    }
  }
}

export async function searchTrains(query) {
  try {
    const result = await request(`/api/v1/search/train?q=${encodeURIComponent(query)}`, {}, 300_000);
    if (result?.error || result?.success === false) throw new Error(result.error || 'Train search failed.');
    return result;
  } catch (error) {
    try {
      return await searchOfflineTrains(query);
    } catch (offlineError) {
      throw new Error(`Train search unavailable: ${error.message} Offline timetable: ${offlineError.message}`);
    }
  }
}

export async function findDirectTrains(from, to, date = istDate()) {
  return request("/api/v1/search/route", {
    method: "POST",
    body: JSON.stringify({ from, to, date }),
  }, 300_000);
}

export async function resolveLokoNames({ stations = [], trains = [] } = {}) {
  return request("/api/v1/resolve/names", {
    method: "POST",
    body: JSON.stringify({ request_stations: stations, request_trains: trains }),
  }, 300_000);
}

export async function fetchLokoTrainStatus(trainNumber, date = istDate()) {
  return request("/api/v1/train/live/status", {
    method: "POST",
    body: JSON.stringify({ train_number: String(trainNumber), date }),
  }, 60_000);
}

export async function fetchLokoTrainSchedule(trainNumber, stopFrom, stopTo) {
  return request("/api/v1/train/schedule", {
    method: "POST",
    body: JSON.stringify({
      train: String(trainNumber),
      ...(stopFrom ? { stop_from: stopFrom } : {}),
      ...(stopTo ? { stop_to: stopTo } : {}),
    }),
  }, 300_000);
}

export async function fetchLokoStationLive(station, destination, hours = 3) {
  return request("/api/v1/station/live", {
    method: "POST",
    body: JSON.stringify({ station, d: destination, hrs: hours }),
  }, 60_000);
}

export async function fetchLokoStationSchedule(stationCode, date) {
  try {
    const result = await request("/api/v1/station/schedule", {
      method: "POST",
      body: JSON.stringify({ station_code: stationCode }),
    }, 300_000);
    if (Array.isArray(result?.trains) && result.trains.length) return result;
    throw new Error('Loko returned no station schedule.');
  } catch (error) {
    try {
      return await getOfflineStationSchedule(stationCode, date || istDate());
    } catch (offlineError) {
      throw new Error(`Station timetable unavailable: ${error.message} Offline timetable: ${offlineError.message}`);
    }
  }
}

export async function fetchLokoLiveMap() {
  return request("/api/v1/live/map", { method: "GET" }, 300_000);
}

export async function fetchLokoExceptions(date = istDate()) {
  return request(`/api/v1/live/exceptions?date=${encodeURIComponent(date)}&limit=100`, {
    method: "GET",
  }, 300_000);
}

export function getLokoStop(status, stationCode) {
  if (!Array.isArray(status?.days_schedule)) return null;
  return status.days_schedule.find((stop) =>
    String(stop.station_code || "").toUpperCase() === String(stationCode || "").toUpperCase()
  ) || null;
}

export function summarizeLokoStatus(status, stationCode) {
  const stop = getLokoStop(status, stationCode);
  return {
    runningStatus: status?.running_status || status?.["running status"] || "unknown",
    delayMin: Number.isFinite(Number(stop?.delay_in_arrival))
      ? Number(stop.delay_in_arrival)
      : Number(status?.delay || 0),
    platform: stop?.platform ? String(stop.platform) : null,
    station: stop?.station_code || stationCode || null,
    actualArrival: stop?.actual_arrival_time || null,
    scheduledArrival: stop?.sch_arrival_time || null,
    lastUpdated: status?.lastUpdateIsoDate || status?.lastUpdated || null,
    source: status?.fallback_source || "loko",
  };
}
