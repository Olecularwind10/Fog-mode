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

```mermaid
flowchart LR
  P1[P1 replay engine] --> Fixtures[Verified replay snapshots]
  Fixtures --> Replay[Replay Lab]
  AWS[AWS /replay/run] --> Replay
  Replay --> Charts[Uncertainty and P_miss charts]
  Replay --> Audit[Playback and audit trace]
```

## Loko live data

The Replay Lab and Trip overview can read [Loko API](https://loko.devh.in/docs) data.
In Journey setup, select a Loko station and two trains, then save the journey. The overview
evaluates the incoming train's station delay and the outgoing train's estimated departure using
a browser implementation of the core risk model. It uses the mapped transfer buffer where
available and a platform heuristic otherwise.
The journey date is the arrival day at the transfer station. Train origin dates are derived
from the timetable's station day number, including overnight connections.

The overview shows estimated arrival/departure times, scheduled times, delays and reported
platforms. Journey selections are saved in browser storage and restored on reload. The overview
fetches on opening, on returning to the tab after at least a minute, and on **Refresh Loko status**.
Risk and feed age are recalculated locally each minute. Responses are cached for one minute and
requests time out after 8 seconds.

Loko asks clients to avoid repeated API calls. If your deployment has Loko partner access for
automatic polling, set `VITE_LOKO_AUTHORIZED_POLL_SECONDS` to the interval allowed by that access
(at least 60 seconds). Checks then run while the overview is visible. Automatic polling is off
by default. The browser does not send alerts.
Loko journeys are evaluated locally and are not saved to the AWS trip service.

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
Loko is accessed only through the public Loko API documented at https://loko.devh.in/docs and is used for live-context resolution, not P1/P2 replay calculations.
RailRadar integration is optional and unofficial; it must not be presented as an NTES or official railway guarantee.
Open-Meteo and TrainRadar references, if added, require their own source/API attribution and are not currently used by Replay Lab.
P1 data and station-map fixtures are demo/illustrative assets, not an official railway timetable or geospatial map.

## Report freshness and key limitations

- NTES: this project does not claim official NTES data or NTES guarantee coverage.
- "No fresh report" means the fresh live feed was unavailable or stale; it must not be interpreted as a safe train report.
- Trip identity is currently limited to `(train_no, journey_start_date)`. The model does not yet distinguish every operating run, coach, PNR, or cross-date reroute edge case.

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
