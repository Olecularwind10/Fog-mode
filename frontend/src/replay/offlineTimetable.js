const timetableUrl = '/data/timetable.v1.json.gz';
let timetablePromise;

function validateTimetable(data) {
  if (!data?.meta?.startDate || !data?.meta?.endDate ||
      !data.stations || !data.trains || !data.services || !data.byStation) {
    throw new Error('The offline timetable has an unsupported format.');
  }
  return data;
}

export async function loadOfflineTimetable() {
  if (!timetablePromise) {
    timetablePromise = (async () => {
      const response = await fetch(timetableUrl);
      if (!response.ok) throw new Error(`Offline timetable unavailable (${response.status}).`);

      const bytes = await response.arrayBuffer();
      const isGzip = new Uint8Array(bytes)[0] === 0x1f && new Uint8Array(bytes)[1] === 0x8b;
      if (!isGzip) return validateTimetable(JSON.parse(new TextDecoder().decode(bytes)));
      if (typeof DecompressionStream !== 'function') {
        throw new Error('This browser cannot decompress the offline timetable.');
      }
      const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
      const data = JSON.parse(await new Response(stream).text());
      return validateTimetable(data);
    })().catch(error => {
      timetablePromise = undefined;
      throw error;
    });
  }
  return timetablePromise;
}

function dateParts(date) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(date))) {
    throw new Error('Choose a valid journey date to use the offline timetable.');
  }
  const parsed = new Date(`${date}T00:00:00Z`);
  if (!Number.isFinite(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== date) {
    throw new Error('Choose a valid journey date to use the offline timetable.');
  }
  return parsed;
}

function timetableDate(date) {
  return date.replaceAll('-', '');
}

function serviceRuns(data, train, stationDate, stopDay) {
  const originDate = new Date(stationDate);
  originDate.setUTCDate(originDate.getUTCDate() - Math.max(0, stopDay - 1));
  const date = originDate.toISOString().slice(0, 10);
  const compactDate = timetableDate(date);
  if (compactDate < data.meta.startDate || compactDate > data.meta.endDate) return false;
  const service = data.services[train[2]];
  if (typeof service !== 'string') return false;
  const weekday = ['MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN'][(originDate.getUTCDay() + 6) % 7];
  const serviceDayIndex = data.meta.dayOrder.indexOf(weekday);
  return serviceDayIndex >= 0 && service[serviceDayIndex] === '1';
}

function formatTime(minutes) {
  if (!Number.isFinite(minutes)) return '';
  const minuteOfDay = ((minutes % 1440) + 1440) % 1440;
  return `${String(Math.floor(minuteOfDay / 60)).padStart(2, '0')}:${String(minuteOfDay % 60).padStart(2, '0')}`;
}

function stopDay(minutes) {
  return Number.isFinite(minutes) ? Math.floor(minutes / 1440) + 1 : null;
}

export async function searchOfflineStations(query) {
  const data = await loadOfflineTimetable();
  const needle = String(query || '').trim().toLowerCase();
  if (!needle) return [];
  return Object.entries(data.stations)
    .filter(([code, station]) => code.toLowerCase().includes(needle) ||
      String(station[0] || '').toLowerCase().includes(needle))
    .slice(0, 20)
    .map(([code, station]) => ({code, name: station[0] || code}));
}

export async function searchOfflineTrains(query) {
  const data = await loadOfflineTimetable();
  const needle = String(query || '').trim().toLowerCase();
  if (!needle) return [];
  return Object.entries(data.trains)
    .filter(([number, train]) => number.toLowerCase().includes(needle) ||
      String(train[0] || '').toLowerCase().includes(needle))
    .slice(0, 20)
    .map(([number, train]) => ({number, name: train[0] || number}));
}

export async function getOfflineStationSchedule(stationCode, date) {
  const data = await loadOfflineTimetable();
  const stationDate = dateParts(date);
  const compactDate = timetableDate(date);
  if (compactDate < data.meta.startDate || compactDate > data.meta.endDate) {
    throw new Error(`Offline timetable covers ${data.meta.startDate} through ${data.meta.endDate} only.`);
  }

  const code = String(stationCode || '').toUpperCase();
  const station = data.stations[code];
  if (!station) throw new Error(`Station ${code || '(unknown)'} is not in the offline timetable.`);

  const trains = (data.byStation[code] || []).flatMap(([number, , arrivalMinute, departureMinute]) => {
    const train = data.trains[number];
    if (!train) return [];
    const arrivalDay = stopDay(arrivalMinute);
    const departureDay = stopDay(departureMinute);
    const serviceDay = departureDay ?? arrivalDay;
    if (serviceDay === null || !serviceRuns(data, train, stationDate, serviceDay)) return [];
    return [{
      train_number: number,
      train_name: train[0] || number,
      arr_time: formatTime(arrivalMinute),
      dep_time: formatTime(departureMinute),
      arr_day_num: arrivalDay,
      dep_day_num: departureDay,
      day_num: serviceDay,
      platform: '',
      runs_on: data.services[train[2]],
      src_code: train[3],
      dst_code: train[4],
      sort_minute: arrivalMinute ?? departureMinute
    }];
  }).sort((a, b) => a.sort_minute - b.sort_minute || a.train_number.localeCompare(b.train_number))
    .map(({sort_minute, ...train}) => train);

  return {
    station_code: code,
    station_name: station[0] || code,
    trains,
    source: 'offline'
  };
}
