# floodcheck (Python SDK)

Thin, zero-bloat `httpx` sync & async Python client for **FloodCheck API v3.0**.

## Installation

```bash
pip install floodcheck
```

For local development from this directory:

```bash
pip install -e ".[dev]"
```

## Quick Start

### Direct FloodCheck API Mode (Default, Prepaid Credits)

Get an API key at `https://floodcheck.us/#developers`:

```python
from floodcheck import FloodCheckClient

with FloodCheckClient(api_key="YOUR_FLOODCHECK_API_KEY") as client:
    print(client.credits())
    report = client.risk_summary(address="326 W Marion Ave, Punta Gorda, FL 33950")
    print(report["risk"]["score"], report["risk"]["badge_level"])

    # RFC 7946 GeoJSON Feature
    geojson = client.flood_zone(lat=26.9298, lon=-82.0454, format="geojson")
    print(geojson["type"], geojson["geometry"])
```

### RapidAPI Gateway Mode (Secondary)

```python
from floodcheck import FloodCheckClient

with FloodCheckClient(rapidapi_key="YOUR_RAPIDAPI_KEY") as client:
    report = client.risk_summary(address="326 W Marion Ave, Punta Gorda, FL 33950")
    print(report["risk"]["score"])
```

### Direct Railway Origin Mode

```python
from floodcheck import FloodCheckClient

with FloodCheckClient(web_app_secret="YOUR_WEB_APP_SECRET") as client:
    batch = client.batch_risk([
        {"id": "1", "address": "326 W Marion Ave, Punta Gorda, FL 33950"},
        {"id": "2", "lat": 26.9298, "lon": -82.0454},
    ])
    print(batch["summary"])
```

### Async Client

```python
import asyncio
from floodcheck import AsyncFloodCheckClient

async def main():
    async with AsyncFloodCheckClient(api_key="YOUR_FLOODCHECK_API_KEY") as client:
        depth = await client.surge_depth(lat=26.9298, lon=-82.0454, category=3)
        print(depth["surge_depth"])

asyncio.run(main())
```

## Environment Variables

If `api_key` / `rapidapi_key` / `web_app_secret` are omitted, the client checks:

- `FLOODCHECK_API_KEY` (default: `X-API-Key` against `https://api.floodcheck.us`)
- `FLOODCHECK_RAPIDAPI_KEY` (and optional `FLOODCHECK_RAPIDAPI_HOST`)
- `FLOODCHECK_APP_SECRET` (for direct Railway `X-Web-App-Secret` mode)
- `FLOODCHECK_BASE_URL` (override base URL)

## Methods

- `health()`: `GET /health`
- `credits()`: `GET /v1/credits`
- `flood_zone(lat, lon, *, format="json")`: `GET /v1/flood-zone`
- `flood_zone_by_address(address, *, format="json")`: `GET /v1/flood-zone/by-address`
- `storm_surge(*, address=None, lat=None, lon=None, format="json")`: `GET /v1/storm-surge`
- `surge_depth(*, address=None, lat=None, lon=None, category=None, format="json")`: `GET /v1/surge-depth`
- `risk_summary(*, address=None, lat=None, lon=None, format="json")`: `GET /v1/risk-summary`
- `batch_risk(items, *, format="json")`: `POST /v1/risk-summary/batch`
