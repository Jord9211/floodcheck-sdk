# @jordysupport/floodcheck (TypeScript SDK)

Zero-bloat native `fetch` TypeScript/JavaScript SDK for **FloodCheck API v3.0**. Zero runtime dependencies.

## Installation

```bash
npm install @jordysupport/floodcheck
```

## Quick Start

### RapidAPI Gateway Mode (Default)

```ts
import { FloodCheckClient } from "@jordysupport/floodcheck";

const client = new FloodCheckClient({
  apiKey: process.env.FLOODCHECK_RAPIDAPI_KEY,
});

const report = await client.riskSummary({
  address: "326 W Marion Ave, Punta Gorda, FL 33950",
});
console.log(report.risk?.score, report.risk?.badge_level);

// RFC 7946 GeoJSON Feature
const geojson = await client.floodZone({
  lat: 26.9298,
  lon: -82.0454,
  format: "geojson",
});
console.log(geojson.type, geojson.geometry);
```

### Direct Railway Mode

```ts
import { FloodCheckClient } from "@jordysupport/floodcheck";

const client = new FloodCheckClient({
  webAppSecret: process.env.FLOODCHECK_APP_SECRET,
});

const batch = await client.batchRisk({
  items: [
    { id: "1", address: "326 W Marion Ave, Punta Gorda, FL 33950" },
    { id: "2", lat: 26.9298, lon: -82.0454 },
  ],
});
console.log(batch.summary);
```

## Methods

- `health()` — `GET /health`
- `floodZone({ lat, lon, format? })` — `GET /v1/flood-zone`
- `floodZoneByAddress({ address, format? })` — `GET /v1/flood-zone/by-address`
- `stormSurge({ address?, lat?, lon?, format? })` — `GET /v1/storm-surge`
- `surgeDepth({ address?, lat?, lon?, category?, format? })` — `GET /v1/surge-depth`
- `riskSummary({ address?, lat?, lon?, format? })` — `GET /v1/risk-summary`
- `batchRisk({ items, format? })` — `POST /v1/risk-summary/batch`
