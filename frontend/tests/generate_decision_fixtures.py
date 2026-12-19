"""Regenerate decision-parity.json from the Python engine at the repository root."""
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
from core.decision_engine import evaluate_poll

scenarios = [
    [dict(now_min=100, sched_arr_1_min=120, sched_dep_2_min=140,
          mu_buf_min=10, sigma_buf_min=2, delay_min=d) for d in (0, 7, 15, 0, 0, 0)],
    [dict(now_min=100 + i * 6, sched_arr_1_min=140, sched_dep_2_min=155,
          mu_buf_min=10, sigma_buf_min=3, delay_min=d, sensitivity="cautious",
          stale_min=stale, is_confirmed_ping=stale == 0)
     for i, (d, stale) in enumerate(((2, 0), (5, 0), (9, 0), (9, 20), (20, 0)))],
    [dict(now_min=200, sched_arr_1_min=180, sched_dep_2_min=201,
          mu_buf_min=8, sigma_buf_min=2, delay_min=15)],
]
fixtures = []
for inputs in scenarios:
    state = None
    rows = []
    for i, args in enumerate(inputs):
        event, state = evaluate_poll(poll_index=i + 1, prev_state=state, **args)
        keys = ("p_miss", "margin_min", "sigma_eff", "state", "feed_stale",
                "next_poll_min", "velocity_v_d", "projected_drift_min")
        rows.append({"input": args, "expected": {key: event[key] for key in keys}})
    fixtures.append(rows)
Path(__file__).with_name("decision-parity.json").write_text(json.dumps(fixtures, indent=2) + "\n", encoding="utf-8")
