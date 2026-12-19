import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {previewRoute,previewRisk} from '../src/commuter/route.js';

const {stations}=JSON.parse(readFileSync(new URL('../../data/demo_station_graphs.json',import.meta.url),'utf8'));
for (const graph of stations) {
  test(graph.station_code+' previews coach-position routes',()=>{
    const settings={fromPf:graph.default_from_pf,toPf:graph.default_to_pf,
      fromPosition:'rear',toPosition:'front',profile:'lift_only',familiar:true,sensitivity:'balanced'};
    const route=previewRoute(graph,settings);
    assert.ok(route);
    assert.ok(route.shortest_path_ids[0].endsWith('_REAR'));
    assert.ok(route.shortest_path_ids.at(-1).endsWith('_FRONT'));
    assert.ok(route.distance_m>0);
    const risk=previewRisk(route,settings,{time:'18:12'},{time:'18:30'});
    assert.ok(risk.p_miss>=0 && risk.p_miss<=1);
  });
}
