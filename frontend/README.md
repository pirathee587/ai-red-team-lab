# Angular dashboard

This is the Angular CLI generated standalone application. It provides routed placeholders for dashboard, scan history, findings, and reports; application features are intentionally deferred.

## Development

```sh
npm ci
npm start
```

Open `http://localhost:4200`. The API service uses the environment URL in `src/environments/environment.ts` during development. Production builds replace it with `environment.production.ts`; the frontend Docker image accepts `FRONTEND_API_URL` as a build argument. This URL is public and must not contain credentials.

## Build and tests

```sh
npm run build
npm test -- --watch=false
```

Static assets belong under `src/assets/`. Do not put secrets or private test data in the frontend.
