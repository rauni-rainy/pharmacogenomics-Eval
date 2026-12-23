# Prakriti web app

Start the FastAPI process using the [repository instructions](../../README.md). Run these commands in `apps/web` with Node.js 22.

```sh
npm ci
npm run dev -- --hostname 127.0.0.1
```

Open [the synthetic demo](http://127.0.0.1:3000/report/complete). Change to the missing-site control, inspect the withheld pattern and download the corresponding PDF.

The browser uses same-origin `/api/*` requests. Next rewrites them to `http://127.0.0.1:8000` by default. If the API is elsewhere, set `PRAKRITI_API_BASE` in the Next process before starting development or building. Never put the local upload token in a public environment variable. The API controls whether upload routes exist.

```sh
npm run lint
npx tsc --noEmit --incremental false
npm run build
npm run start -- --hostname 127.0.0.1
```

The report contract lives in [src/lib/api.ts](src/lib/api.ts). A schema mismatch displays an error. The site uses local system fonts and needs no external font requests during the build.
