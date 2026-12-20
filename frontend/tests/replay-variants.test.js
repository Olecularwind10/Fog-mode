import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const variants=JSON.parse(readFileSync(new URL('../src/replay/replayVariants.json',import.meta.url),'utf8'));

test('each scenario and profile has complete, finite simulation traces',()=>{
  assert.equal(Object.keys(variants).length,4);
  for(const profiles of Object.values(variants)){
    assert.equal(Object.keys(profiles).length,4);
    for(const modes of Object.values(profiles)){
      for(const mode of ['dropout','platform','both']){
        const trace=modes[mode];
        assert.ok(trace.fog_mode_results.length>1);
        assert.equal(trace.fog_mode_results.length,trace.naive_results.length);
        for(const poll of trace.fog_mode_results){
          assert.ok(Number.isFinite(poll.p_miss));
          assert.ok(poll.p_miss>=0&&poll.p_miss<=1);
        }
      }
      assert.ok(modes.dropout.fog_mode_results.some(poll=>poll.stale_min>=15));
      assert.equal(modes.platform.to_pf,modes.both.to_pf);
      assert.notEqual(modes.platform.to_pf,modes.dropout.to_pf);
    }
  }
});
