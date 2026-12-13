# Angular dashboard

This is a standalone Angular application. The overview dashboard reads sanitized assessment runs and normalized findings from the local FastAPI API. Scan history, findings, and reports retain their routed placeholder pages until their dedicated features are implemented.

## Development

```sh
npm ci
npm start
```

Open `http://localhost:4200`. The API service uses the environment URL in `src/environments/environment.ts` during development. Production builds replace it with `environment.production.ts`; the frontend Docker image accepts `FRONTEND_API_URL` as a build argument. This URL is public and must not contain credentials.

The dashboard displays run status counts, finding severity counts, recent run metadata, and safe tool/model provenance. It has explicit loading, empty, partial-failure, and retry states. The backend must be running at the configured API URL; persistence endpoints require the backend's configured local authorization settings.

## Build and tests

```sh
npm run build
npm test -- --watch=false
```

Static assets belong under `src/assets/`. Do not put secrets or private test data in the frontend.

The dashboard never renders raw prompts, model responses, scanner transcripts, credentials, or unrestricted evidence. Use synthetic records and authorized local targets only.
