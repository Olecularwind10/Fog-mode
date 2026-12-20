# Commuter frontend

From `frontend/`, run `npm ci`, then `npm run dev`. Use `npm run build` to produce the static site in `frontend/dist`.

The default mode uses sample schedules and illustrative risk values. Journey, mobility and alert settings are available in the navigation. The map and platform-change simulation have been removed.

Set `VITE_API_BASE_URL` to the API Gateway base URL at build time to use the shared trip endpoints. Configure CORS for the hosting origin. Live trip creation occurs when a settings form is saved. The backend must accept the form fields in `frontend/src/api.js`.

For Amplify Hosting, connect the repository and use the included `amplify.yml`. Set the API environment variable in the Amplify build settings when the backend is available. Hosting has not been deployed from this workspace.

The bundled `frontend/public/data/timetable.v1.json.gz` is served at `/data/timetable.v1.json.gz`. Station search, train search, and station schedules try Loko first and use this timetable if Loko is unavailable. The timetable is date-limited (see its `meta.startDate` and `meta.endDate`); it provides scheduled services only, not live delays, positions, or platforms. The browser decompresses it on first fallback use.

When a selected journey has a valid schedule but no confirmed live delay, the dashboard shows a clearly labeled scheduled-only miss-probability estimate. It assumes the incoming train is on time and uses a generic transfer buffer where no mapped station route exists; do not treat it as a live prediction.

To check the offline fallback, run `node --test frontend/tests/offline-timetable.test.js`. The regular static-site build is `npm run build`.
