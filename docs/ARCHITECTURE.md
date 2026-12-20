# Fog Mode Architecture

## Runtime flow

```mermaid
flowchart LR
  UI[React + Vite Commuter UI] --> GW[API Gateway HTTP API]
  Replay[Replay Lab] --> GW
  GW --> Reg[register_trip Lambda]
  GW --> Eval[evaluate_trip Lambda]
  GW --> FB[fallback_lookup Lambda]
  GW --> Sim[simulator_control Lambda]
  Eval --> EV[EventBridge Scheduler]
  EV --> Eval
  Eval --> DB[(DynamoDB Trips, TripEvents, StationGraphs, TrainsSeed, ApiCache)]
  Eval --> SNS[SNS Email + Telegram webhook]
  Eval --> Radar[Optional RailRadar adapter]
```

The P1 Python modules remain the source of truth:

- `core/decision_engine.py` computes uncertainty, P_miss, hysteresis, cooldown, stale-feed flags, and replay output.
- `core/station_graph.py` computes profile-aware routes and transfer buffers.
- `core/fallbacks.py` finds and ranks backup trains.

## Loko live-data adapter

The Replay Lab uses the public [Loko API](https://loko.devh.in/docs) from the browser for
user-triggered live context:

- `/api/v1/train/live/status` supplies normalized delay, platform, running state, and ETA fields.
- `/api/v1/train/schedule` supplies current train timetable context.
- `/api/v1/station/live` supplies near-term station movements.
- `/api/v1/search/route` supplies direct route candidates.
- `/api/v1/resolve/names` supplies station and train-name resolution.

Loko data is attached as `loko_live` metadata only. P_miss, sigma_eff, hysteresis, cooldown,
fallback ranking, and replay decisions continue to come exclusively from P1 or P2. This preserves
the audit contract and avoids reimplementing decision math in JavaScript.

The P3 commuter frontend uses `POST /trips`, `GET /trips/{trip_id}`, and the existing station-map contract. The P4 Replay Lab calls `POST /replay/run` when `VITE_API_BASE_URL` is set and otherwise uses verified P1 snapshots.

## AWS service roles

| Service | Region / role | Cost posture |
|---|---|---|
| API Gateway HTTP API | `ap-south-1`; shared API routing | AWS free-tier allowance |
| Lambda | Python 3.13/3.14; evaluation and replay handlers | 1M monthly requests free |
| EventBridge Scheduler | Adaptive one-time `at()` polling | 14M monthly free invocations |
| DynamoDB | Trip, event, graph, seed, and cache tables | 25 GB / 25 RCU-WCU free tier |
| SNS | Email and optional Telegram webhook fan-out | 1M publishes free |
| Amplify Hosting | React/Vite deployment | Use the account Basic free tier |

No EC2, Docker, NAT, or Fargate is required for the MVP.

## Shared routes

| Route | Purpose | Current P3/P1 status |
|---|---|---|
| `POST /trips` | Register a commuter trip | Implemented in P3 API wrapper contract; live P2 pending |
| `GET /trips/{trip_id}` | Fetch live state | Implemented in P3 API wrapper contract |
| `GET /stations/{station_code}/map` | Profile-aware station route | P1 function contract available |
| `POST /replay/run` | Run a P1 replay trace | P1 engine and SAM ReplayRunFunction route are present; deploy verification remains |
