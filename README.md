# Fog Mode

Fog Mode is an uncertainty-aware two-leg train connection guardian for dense-fog operations on Indian railway journeys.

## Problem

A fixed ETA buffer can look safe while the live train feed is frozen or highly uncertain. Fog Mode combines a dynamic station transfer buffer, delay uncertainty, feed staleness, hysteresis, cooldown, fallback ranking, and a full audit trace.

## Why it is different

| Typical tracker | Fog Mode |
|---|---|
| Fixed ETA plus a small buffer | Staleness-aware P_miss from ETA, walk, delay, and feed uncertainty |
| Alerts on every threshold crossing | Hysteresis and 15-minute cooldown suppress noisy alerts |
| No transfer access context | Dijkstra route through P1 station graphs by mobility profile |
| Manual fallback lookup | Ranked backups with catch probability and extra wait |

## Core implementation

- P_miss: `1 - Phi(margin / sigma_eff)`
- Stale uncertainty: quadrature combination of delay, transfer, and stale-feed variance
- Hysteresis: `WATCHING -> AT_RISK -> CRITICAL -> MISSED`
- Default thresholds: AT_RISK 35% / exit 20%, CRITICAL 70% / exit 50%
- Exit recovery: two consecutive polls below the exit threshold
- Cooldown: 15 minutes, bypassed for escalation or a P_miss increase of at least 20%

The implementation is in [core/decision_engine.py](core/decision_engine.py), [core/station_graph.py](core/station_graph.py), and [core/fallbacks.py](core/fallbacks.py).

## Replay traces

P1 provides four real-ID scenario traces:

- `dense_fog_dropout`
- `noisy_flapping`
- `false_alarm_recovery`
- `confirmed_miss`

P4 Replay fixtures are generated directly by P1 `run_replay()` and contain P1 outputs only. Set `VITE_API_BASE_URL` to use `POST /replay/run`; otherwise the UI displays `LOCAL SNAPSHOT / MOCK`.

## Loko live data

The Replay Lab can read public Indian Railway data from [Loko API](https://loko.devh.in/docs),
using `lokox.devh.in/api/v1/...` for live train status and schedules. Loko status is displayed as
live context and is not used to recalculate P_miss or replay-state decisions in JavaScript.
Loko responses are cached briefly in the browser and protected by an 8-second timeout.

## Local setup

```powershell
cd frontend
npm install
npm run dev
```

```powershell
python -m unittest discover -s core/tests -v
npm install recharts
npm run build
```

Recharts is not present in the current P3 package manifest. P4 uses an internal SVG chart unless P3 installs Recharts explicitly.

## Deployment

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for AWS services and API routes. Deploy P3/P4 through AWS Amplify after P2 provides API Gateway URLs.

## Data and map attribution

P1 train and scenario facts come from the pushed P1 seed data. Station graphs are explicitly illustrative. Platform assignments marked `demo_assigned` and schematic walk times are not official railway maps.

No live RailRadar or other external feed is required for Replay Lab mock mode.

## India SMS

The MVP ships Email plus optional Telegram/webhook delivery. Indian SMS is deferred until TRAI DLT PEID, template, sender ID, and telemarketer registration are available.

## AI coding tools disclosure

Add the exact tools and team members confirmed for this submission before publication.

## Roadmap

- Cognito identity
- Three-plus-leg journeys
- DLT SMS
- Public read-only trip links
- Live RailRadar adapter
- Automated indoor/OSM graph ingestion
