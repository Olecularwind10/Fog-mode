# Fog-mode

## Current frontend scope

The commuter frontend lives in `frontend/src/commuter/` with shared entry and API files in `frontend/src/App.jsx` and `frontend/src/api.js`. The Replay Lab belongs in `frontend/src/replay/`.

The frontend uses navy `#112A46`, light blue `#ACC8E5`, black and white. The station map and platform-change simulation have been removed from the frontend. The original team blueprint below remains available for backend and project planning context.

See [FRONTEND.md](./FRONTEND.md) for setup and hosting instructions.

Here is the **final, locked feature blueprint** for **Fog Mode**—no extra feature creep—organized into six clear modules, followed by a clean **4-person split** and a 24-hour sprint plan tailored to the **Sunday, December 20, 2026 midnight IST** submission cutoff (about 25 hours left from right now).

---

## 1. Complete Feature List (Locked Scope)

Every feature is tagged `[MVP]` (must ship and appear in your demo video) or `[Stretch]` (only if everything else works and is recorded).

### Module A — Commuter Journey Setup & Live Trip Card *(User App)*
* **Two-Leg Trip Entry Form** `[MVP]`
  * Select **Train 1**, **Transfer Station**, **Train 2**, and **Journey Date**, auto-filling scheduled arrival/departure times from DynamoDB.
  * Upfront validation ensuring Train 2 departs after Train 1 at the same transfer junction.
* **Personal Transfer Profile** `[MVP]`
  * Quick chips instead of asking passengers to guess minutes: *Solo / light bag*, *Heavy luggage*, *Senior / slow pace*, and *Step-free / lift-only*.
  * Optional *Familiar with station* vs. *First time here* toggle adding a small wayfinding cushion.
* **Alert Channel & Sensitivity Picker** `[MVP]`
  * Email input (Amazon SNS) plus optional Telegram Chat ID / webhook toggle for instant mobile pop-ups.
  * Sensitivity toggle: *Balanced* (default) vs. *Cautious* (lowers the `AT_RISK` trigger slightly for night trains or tight schedules).
* **Live Trip Status Card** `[MVP]`
  * High-contrast mobile-first card showing current state pill (`WATCHING`, `AT_RISK`, `CRITICAL`, `MISSED`), `P_miss` percentage, spare margin vs. doubt range (e.g., *"+2 min margin ± 6 min doubt"*), **`FEED_STALE`** badge showing silent minutes, and *"Next background check in X min"* tied to the real EventBridge schedule.
* **Shareable Read-Only Trip Link** `[Stretch]`
  * Public `/trip/<trip_id>` link so family waiting at the destination can check live connection risk.

### Module B — Interactive Station Transfer Maps *(Graph-Powered SVG)*
* **Curated Station Graph JSON (`StationGraphs` in DynamoDB)** `[MVP]`
  * Hand-build **2–3 demo junctions** as compact node-edge graphs (platforms, foot overbridges, stairs, lifts, escalators) with `walk_min`, `step_free`, and `crowd_factor` attributes—labeled explicitly as illustrative schematic layouts.
* **Single Source of Truth for Math & UI** `[MVP]`
  * Pure-Python Dijkstra shortest-path lookup (`heapq`) in Lambda filters out `step_free: false` edges for heavy-luggage / senior / lift-only profiles and outputs the exact walk time ($\mu_{\text{buf}}$) straight into the decision engine.
* **Reusable `<StationMapSVG/>` Component** `[MVP]`
  * Metro-style dark-mode SVG showing horizontal platform bars, stairs/lift nodes, and the highlighted optimal path (dimming stairs when *Lift-only* is selected). Zero paid map tiles required.
* **Profile-Aware Live Route Flip** `[MVP]`
  * Toggling mobility profiles beneath the map visibly reroutes the path *and* recalculates $\mu_{\text{buf}}$, spare margin ($M$), and $P_{\text{miss}}$ together.
* **Last-Minute Platform Change Visual** `[MVP]`
  * Triggering a platform switch (e.g., *PF 2 → PF 6*) redraws the SVG path, inflates $\mu_{\text{buf}}$, pushes $P_{\text{miss}}$ past threshold, and fires an alert.
* **Live Platform & Coach Hint Hook** `[Stretch]`
  * In Live mode, pull platform numbers and coach positions from RailRadar (`GET /v1/trains/{number}/live`, `GET /v1/stations/{code}/live`, `GET /v1/trains/{number}/coaches/{station}`) where available to highlight the nearest FOB.
* **Unmapped Station Fallback** `[MVP]`
  * Stations outside your 2–3 curated graphs still work using default `same_platform` / `adjacent_fob` / `far_fob` heuristics and a subtle *"Schematic map coming soon"* note.

### Module C — Uncertainty & Decision Engine *(Core AWS Backend)*
* **Dynamic Transfer Buffer ($\mu_{\text{buf}}, \sigma_{\text{buf}}$)** `[MVP]`
  * Computes Dijkstra base walk time × peak-hour crowd multiplier × fog-visibility multiplier + accessibility/navigation offset, plus transfer spread ($\sigma_{\text{buf}}$).
* **Staleness-Aware Variance ($\sigma_{\text{eff}}$) & Velocity** `[MVP]`
  * Widens arrival uncertainty as confirmed updates go silent ($\Delta t_{\text{stale}}$ grows $\sigma_{\text{eff}}$) alongside historical route jitter ($\sigma_{\text{delay}}$) and walking jitter ($\sigma_{\text{buf}}$).
  * Adds a conservatively capped delay velocity ($v_d$) across the last 3 pings so one wild GPS jump doesn't fake a massive delay.
* **Miss Probability ($P_{\text{miss}}$)** `[MVP]`
  * Evaluates $P_{\text{miss}} = 1 - \Phi(M / \sigma_{\text{eff}})$ in pure Python (`math.erf`)—zero ML dependencies or heavy Lambda layers.
* **4-State Hysteresis Machine + `FEED_STALE` Flag** `[MVP]`
  * `WATCHING` → `AT_RISK` (enter $\ge 0.35$, exit $\le 0.20$ for 2 consecutive polls) → `CRITICAL` (enter $\ge 0.70$, exit $\le 0.50$ for 2 consecutive polls) → `MISSED` (terminal).
  * Orthogonal `FEED_STALE` flag notifies once per dropout episode when updates stall inside the final 90 minutes.
* **Anti-Spam & Idempotency Guardrails** `[MVP]`
  * 15-minute cooldown between same-level alerts (bypassed only on state escalation or $\Delta P_{\text{miss}} \ge 0.20$).
  * DynamoDB `ConditionExpression` atomic updates prevent retries or overlapping runs from double-sending alerts.
* **Adaptive Polling Scheduler** `[MVP]`
  * One-time `at()` schedules via **Amazon EventBridge Scheduler** (14M free invocations/month): polls every 20–30 min far out, 5–10 min inside 90 min, and 2 min inside 30 min or while `AT_RISK`, stopping cleanly at `MISSED` or `COMPLETED`.
* **Dual-Mode Transit Adapter (`live` | `sim`)** `[MVP]`
  * Single interface swapping between scripted fog replays and **RailRadar** (`[https://api.railradar.in](https://api.railradar.in)`, free tier 500 req/month, 30 req/min), caching live responses in DynamoDB with a short TTL and falling back to last-known state + staleness penalty on timeouts or HTTP 429.
* **Seeded Base Dataset** `[MVP]`
  * Filtered slice of 15–30 real trains passing through your 2–3 demo hubs plus pre-aggregated `(train_no, station_code)` `mean_delay` and `std_delay` loaded into DynamoDB.

### Module D — Ranked Fallback & Recovery Planner
* **Next-Service Candidate Finder** `[MVP]`
  * Queries trains departing after $\mu_{\text{arr},1} + \mu_{\text{buf}}$ from DynamoDB (optional live hook via RailRadar `GET /v1/trains/between/{from}/{to}`).
* **Multi-Factor Fallback Ranking** `[MVP]`
  * Ranks options by **catch probability** (same `P_miss` check on the backup), **extra wait time**, and **platform transfer ease**—avoiding another tight sprint.
* **Consequence-Aware Alert Timing** `[MVP]`
  * Adjusts warning urgency based on fallback gap: relaxed when the next train is 10 min away, earlier warning if it's 3 hours later or the last train of the night.
* **One-Click "Switch to Backup"** `[Stretch]`
  * Replaces Leg 2 in DynamoDB so Fog Mode continues tracking the new connection automatically.

### Module E — Alerting & Audit Log *(Amazon SNS + DynamoDB)*
* **5 Deterministic Alert Templates** `[MVP]`
  * `AT_RISK`, `CRITICAL`, `FEED_STALE`, `RECOVERED`, and `MISSED`—fast, zero hallucination risk, no LLM cost.
* **Multi-Channel Fan-Out** `[MVP]`
  * **Amazon SNS → Email** (guaranteed instant delivery for demo) **+** **SNS → Lambda HTTPS Webhook** pushing to a Telegram bot for real-time phone pop-ups (keep SNS topic design TRAI DLT-ready for Indian SMS, since local India routes are only supported in `ap-south-1`/`ap-south-2` and require PEID, template ID, sender ID, telemarketer chain ID, and corporate docs).
* **Full Decision Audit Log (`TripEvents` Table)** `[MVP]`
  * Stores *every* poll—`delay_min`, `stale_min`, `sigma_eff`, `p_miss`, `state`, and `decision` (`SENT`, `SUPPRESSED_HYSTERESIS`, `SUPPRESSED_COOLDOWN`, or `NO_ACTION`)—powering "Proof of Silence".

### Module F — Replay Lab & "Proof of Silence" Dashboard *(Demo Showcase)*
* **4 Pre-Loaded Fog Scenarios** `[MVP]`
  * *Dense Fog + 30-Min Signal Dropout* (shows widening $\sigma_{\text{eff}}$ + `FEED_STALE`).
  * *Noisy Flapping Signal* (±6 min alternating pings proving hysteresis prevents spam).
  * *False Alarm Recovery* (delay drops back—proves calm restraint + single `RECOVERED`).
  * *Confirmed Miss* (escalates cleanly to `MISSED` with ranked fallbacks).
* **Split Side-by-Side Comparison Counter** `[MVP]`
  * Runs the same ping trace through **Naive 10-Min Rule** vs. **Fog Mode** live (e.g., `Naive: 5 contradicting alerts` vs. `Fog Mode: 1 alert sent | 4 noisy triggers suppressed`).
* **Interactive Uncertainty Timeline Chart** `[MVP]`
  * Plots Train 1 ETA with a shaded $\pm\sigma_{\text{eff}}$ ribbon (widening visually when updates freeze), Train 2 cutoff line, `P_miss` curve, and markers for **Sent** vs. **Suppressed** polls.
* **Playback Controls & "Why?" Inspector** `[MVP]`
  * Play / Pause / Step-1-Poll / 10× Speed controls; clicking any dot opens a plain-English explanation (*"Poll #7: P_miss hit 39% after 22 min without a ping. Margin +2 min < doubt ±6 min → Alert sent"*).
* **Chaos Injectors** `[Stretch]`
  * Manual demo buttons: *Drop GPS Feed (+15 min)*, *Add Fog Slowdown*, *Switch to Heavy Luggage*, and *Simulate Platform Change (PF 2 → PF 6)*.

### Intentionally Deferred *(Do NOT Build Tonight)*
Cognito login, 3+ leg itineraries, live cancellation/diversion feeds, TRAI DLT SMS registration, LLM-written alerts, OSM automated indoor scraping, and outdoor last-mile routing. List these cleanly under **Roadmap** in your README.

---

## 2. Clean 4-Person Team Split

Since WeMakeDevs judges **only** what appears in your **under-3-minute YouTube video**, writeup, and GitHub repo—with no live call—ownership needs to end at a working recording, not just merged code.

| Team Member | Track / Ownership | Exact Deliverables | Primary Stack |
| :--- | :--- | :--- | :--- |
| **Person 1** | **Math, Graph & Data Lead** | `decision_engine.py` (`math.erf`, hysteresis, cooldown), `station_graph.py` (Dijkstra `heapq`), Kaggle slice script (`mean_delay`/`std_delay` for 15–30 trains), 2–3 station graph JSONs, 4 fog scenario JSON traces, Naive-vs-FogMode unit tests | Python 3.13/3.14, Pandas (local prep only), DynamoDB seed JSONs |
| **Person 2** | **AWS Serverless & Alerts Lead** | AWS setup in `ap-south-1` (budgets alert + IAM + 3–4 DynamoDB tables + SNS topic), Lambdas (`register_trip`, `evaluate_trip`, `fallback_lookup`, `simulator_control`), API Gateway HTTP API + CORS, EventBridge Scheduler `at()` loop, DynamoDB `ConditionExpression` dedup, RailRadar `live \| sim` adapter + cache TTL, SNS Email + Telegram webhook | AWS Lambda (Python 3.13/3.14), API Gateway, EventBridge Scheduler, DynamoDB, SNS |
| **Person 3** | **Commuter UI & Station Map Lead** | Two-leg Trip Entry Form, mobility profile chips, alert channel/sensitivity picker, Live Trip Status Card (`P_miss`, margin/doubt, `FEED_STALE`, next-check timer), `<StationMapSVG/>` animated shortest path + profile flip + platform-change visual, mobile-first dark UI, **AWS Amplify Hosting** deploy | React + Vite + Tailwind CSS, SVG, AWS Amplify Hosting |
| **Person 4** | **Replay Lab, QA & Submission Lead** | Replay Lab tab (Naive vs. Fog Mode counter, Recharts/SVG $\pm\sigma_{\text{eff}}$ uncertainty timeline, Play/Pause/Step/10× controls, "Why?" inspector), end-to-end testing in a signed-out browser, architecture diagram, GitHub README (problem + math + DLT note + **AI coding tools disclosure**), **<3-min YouTube demo video** | React (Replay Lab route), Recharts (or custom SVG), OBS/Loom, YouTube |

*(Important AWS note: Free-tier allowances cover Lambda at 1M req/mo, EventBridge Scheduler at 14M/mo, DynamoDB at 25 GB / 25 provisioned RCU-WCU, and SNS at 1M publishes/mo, while Amplify Hosting's Basic tier starts at $0/mo—keep everything serverless with zero EC2/NAT/Fargate to stay at ₹0.)*

---

## 3. Shared API Contract (Lock This in the First 20 Minutes)

Agree on these 4 routes right now so Persons 3 & 4 build against mock JSON while Persons 1 & 2 build the real AWS backend:

* **`POST /trips`** → Creates a trip, validates legs, runs initial Dijkstra + `evaluate_trip`, subscribes SNS email/Telegram, creates first EventBridge schedule. Returns `{ trip_id, alert_state, p_miss, margin_min, sigma_eff, walk_route, fallbacks, next_poll_at }`.
* **`GET /trips/{trip_id}`** → Returns latest trip state + `TripEvents[]` audit array + active station map route + ranked fallback trains.
* **`GET /stations/{station_code}/map?from_pf=2&to_pf=6&profile=lift_only`** → Returns `{ nodes, edges, shortest_path_ids, mu_buf_min, sigma_buf_min, is_fallback_heuristic }`.
* **`POST /replay/run`** → Accepts `{ scenario_id, profile, platform_override? }` and runs the exact `decision_engine.py` over the scenario trace, returning side-by-side `naive_results[]` and `fog_mode_results[]` for the Replay Lab.

*(Bonus: Person 2 deploys a fast `POST /trips/{trip_id}/tick` trigger or uses `simulator_control` so the team doesn't have to wait 2 minutes between EventBridge polls while recording the demo!)*

---

## 4. Remaining ~25-Hour Sprint Timeline

* **Tonight (11:15 PM – 2:00 AM IST):** Lock the 4 JSON contracts, create the GitHub repo + AWS account Budget alert, seed DynamoDB tables, finalize `decision_engine.py` + `station_graph.py` locally with passing unit tests. Persons 3 & 4 scaffold React + Vite + Tailwind + mock data.
* **Sunday Morning (9:00 AM – 1:00 PM IST):** Person 2 deploys all 4 Lambdas, API Gateway, EventBridge Scheduler loop, and verifies one real SNS Email + Telegram alert arriving in an inbox. Person 3 finishes `<StationMapSVG/>` + Trip Card. Person 4 builds the Replay Lab chart + Naive comparison counter.
* **Sunday Afternoon (1:00 PM – 5:30 PM IST):** **Integration freeze.** Swap frontend mocks for live API Gateway URLs, push frontend to AWS Amplify Hosting, test all 4 fog scenarios + profile toggle + platform-change trigger, and plug in RailRadar live toggle if time permits. Cut any unfinished `[Stretch]` item at 5:30 PM sharp.
* **Sunday Evening (5:30 PM – 9:30 PM IST):** Freeze code. Record the **<3-minute YouTube demo video** showing: (1) AWS console proof (Lambda, DynamoDB `TripEvents`, EventBridge schedule, SNS alert arriving), (2) `<StationMapSVG/>` flipping routes on profile/platform change, and (3) Replay Lab's split counter (`Naive: 5 alerts` vs. `Fog Mode: 1 sent | 4 suppressed`). Write the README, explicitly list every AI coding tool used, and verify the YouTube link works in a **signed-out browser**.
* **Sunday Night (9:30 PM – 11:15 PM IST):** Buffer for re-upload/fixes, confirm **all 4 teammates complete mandatory student verification on AWS Builder Center**, and submit well before the **12:00 AM IST** cutoff.

If you want, tell me who's taking which role (or whether you want Person 1's `decision_engine.py` + `station_graph.py` starter code first) and we can generate the files right away.
