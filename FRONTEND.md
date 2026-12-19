# Commuter frontend

From `frontend/`, run `npm ci`, then `npm run dev`. Use `npm run build` to produce the static site in `frontend/dist`.

The default mode uses sample schedules and illustrative risk values. Journey, mobility and alert settings are available in the navigation. The map and platform-change simulation have been removed.

Set `VITE_API_BASE_URL` to the API Gateway base URL at build time to use the shared trip endpoints. Configure CORS for the hosting origin. Live trip creation occurs when a settings form is saved. The backend must accept the form fields in `frontend/src/api.js`.

For Amplify Hosting, connect the repository and use the included `amplify.yml`. Set the API environment variable in the Amplify build settings when the backend is available. Hosting has not been deployed from this workspace.
