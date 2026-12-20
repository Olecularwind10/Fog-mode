# Fog Mode QA Checklist

## Replay Lab

- [ ] Dense-fog scenario widens uncertainty during stale polls.
- [ ] Noisy scenario demonstrates suppressed/duplicated triggers.
- [ ] False-recovery scenario requires two clean exit polls.
- [ ] Confirmed-miss scenario reaches terminal MISSED.
- [ ] Play, Pause, Step -1, Step +1, Reset, 1x/4x/10x, and scrubber work.
- [ ] Clicking chart dots updates the Why inspector.
- [ ] Audit filters and JSON download work.
- [ ] Replay Lab loads at 375 px with no horizontal page overflow.
- [ ] Loading, retry, and mock/live source states are visible.
- [ ] Offline Replay/API failure shows a retry action and does not silently reuse stale P_miss calculations.
- [ ] Train and station skips do not recalculate P_miss in JavaScript.

## Commuter UI

- [ ] Presets load real P1 train IDs and stations.
- [ ] Profile keys match P1 canonical IDs.
- [ ] Station map integration uses P3's actual component contract.
- [ ] Platform switches route to a real P1 platform node.
- [ ] FEED_STALE and alert-state badges render in live mode.

## AWS live verification

- [ ] CloudWatch logs show `register_trip` and `evaluate_trip`.
- [ ] DynamoDB contains `Trips` and `TripEvents` records.
- [ ] EventBridge shows an active adaptive `at()` schedule.
- [ ] SNS delivers the demo email.
- [ ] Telegram webhook delivery is verified if configured.

## Repository hygiene

- [ ] No `.env`, AWS key, webhook token, or SNS credential is committed.
- [ ] No raw CSV is committed.
- [ ] `VITE_API_BASE_URL` is unset for final mock replay build.
- [ ] No `VITE_*` name contains an API key, secret, token, password, AWS key, or credential.
- [ ] No tracked `.env` file, raw CSV, or absolute local path is present.
- [ ] Live API URL is verified before switching away from mock mode.
- [ ] All P1/P3 protected files remain unchanged.
- [ ] Dataset and station-map disclaimers remain intact.
