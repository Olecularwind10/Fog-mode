import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {journeyTimes} from '../src/commuter/lokoMonitor.js';
import {fetchLokoStationSchedule, searchStations, searchTrains} from '../src/replay/lokoApi.js';

const compressedTimetable = readFileSync(new URL('../public/data/timetable.v1.json.gz', import.meta.url));

test('Loko failures fall back to station, train, and date-aware offline schedules', async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async url => {
    if (url === '/data/timetable.v1.json.gz') {
      return new Response(compressedTimetable, {status: 200});
    }
    throw new Error('Loko is unavailable');
  };
  try {
    const stations = await searchStations('Jammu Tawi');
    assert.ok(stations.some(station => station.code === 'JAT' && station.name === 'Jammu Tawi'));

    const trains = await searchTrains('04601');
    assert.ok(trains.some(train => train.number === '04601' &&
      train.name === 'Jammu Tawi Udhampur Special'));

    const schedule = await fetchLokoStationSchedule('JAT', '2026-12-20');
    const train = schedule.trains.find(item => item.train_number === '04601');
    assert.equal(schedule.source, 'offline');
    assert.equal(schedule.station_name, 'Jammu Tawi');
    assert.equal(train.dep_time, '10:40');
    assert.equal(train.dep_day_num, 1);
    assert.equal(train.runs_on, '1111111');

    const weekdaySchedule = await fetchLokoStationSchedule('JAT', '2026-12-24');
    const fridaySchedule = await fetchLokoStationSchedule('JAT', '2026-12-25');
    assert.ok(weekdaySchedule.trains.some(item => item.train_number === '12550'));
    assert.ok(!fridaySchedule.trains.some(item => item.train_number === '12550'));

    await assert.rejects(fetchLokoStationSchedule('JAT', '2027-07-01'),
      /covers 20261220 through 20270630 only/);

    const times = journeyTimes({date: '2026-12-20'},
      {arr_time: '00:02', arr_day_num: 2},
      {dep_time: '01:00', dep_day_num: 2});
    assert.equal(times.firstDate, '2026-12-19');
    assert.equal(times.secondDate, '2026-12-19');
  } finally {
    globalThis.fetch = originalFetch;
  }
});
