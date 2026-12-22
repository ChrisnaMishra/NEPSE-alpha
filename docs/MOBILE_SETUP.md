# NEPSE Alpha on Android and mobile

## Current mobile work

The frontend is configured as an installable Progressive Web App (PWA):
- Web app manifest and app icon are served from the frontend public directory.
- The service worker caches the app shell and built static assets.
- Authenticated API requests under `/api/` are deliberately excluded from caching.
- Mobile navigation, safe-area padding, larger touch targets and horizontally scrollable data tables are enabled.

## Run locally

From the repository root:

```bash
cd frontend
npm ci
npm run dev
```

The Vite development server uses the API at `http://127.0.0.1:8000` by default. Start the backend separately. To point the frontend at another backend during development, set `VITE_API_TARGET`.

For a production build:

```bash
npm ci
npm run build
```

Serve the generated `frontend/dist` directory over HTTPS and route API requests to the backend under the same origin at `/api`. A production deployment must use HTTPS for browser installation and service-worker support.

## Install on Android

1. Open the deployed HTTPS address in Chrome.
2. Use Chrome's **Install app** prompt, or open the three-dot menu and choose **Install app** / **Add to Home screen**.
3. Launch NEPSE Alpha from the phone's home screen.

The app shell can load offline after it has been visited once, but market data, login, portfolio, paper trading and other API-backed features still require the backend and a network connection.

## Data and privacy safeguards

- The service worker must not cache authenticated API responses.
- Never commit passwords, API keys, private portfolio exports or personal account data to this public repository.
- Use a production secret key and HTTPS; do not reuse development credentials.
- NEPSE market data must carry source, timestamp and data-status provenance. Public visibility alone does not establish permission to scrape, store, redistribute or commercially reuse a data source.
- Real-money order execution remains disabled.

## Release verification still required

Before calling the mobile release production-ready:
- Confirm CI is green for the PR.
- Test install and launch on a physical Android phone.
- Verify login/logout, API connectivity, table scrolling, chart interactions and paper-trading flows.
- Test that offline mode never displays stale private account or portfolio data.
- Deploy the frontend and backend to an HTTPS host with persistent database storage and backups.
