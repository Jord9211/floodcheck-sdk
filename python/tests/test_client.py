"""Offline unit tests for the FloodCheck Python SDK using httpx.MockTransport."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from floodcheck import (
    DEFAULT_API_BASE_URL,
    DEFAULT_RAILWAY_BASE_URL,
    DEFAULT_RAPIDAPI_BASE_URL,
    DEFAULT_RAPIDAPI_HOST,
    AsyncFloodCheckClient,
    FloodCheckClient,
    FloodCheckError,
)


def _recording_transport(recorded: list[httpx.Request], status_code: int = 200, payload: dict | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        recorded.append(request)
        body = payload if payload is not None else {"ok": True, "path": request.url.path}
        return httpx.Response(status_code=status_code, json=body)

    return httpx.MockTransport(handler)


def test_direct_api_key_headers_and_default_base_url():
    recorded: list[httpx.Request] = []
    transport = _recording_transport(recorded)

    with FloodCheckClient(api_key="fc_live_test_key", transport=transport) as client:
        assert client.base_url == DEFAULT_API_BASE_URL
        res = client.flood_zone(26.9298, -82.0454)
        assert res["ok"] is True
        creds = client.credits()
        assert creds["ok"] is True

    req = recorded[0]
    assert str(req.url).startswith(DEFAULT_API_BASE_URL + "/v1/flood-zone")
    assert req.headers["x-api-key"] == "fc_live_test_key"
    assert "x-rapidapi-key" not in req.headers
    assert "x-web-app-secret" not in req.headers
    assert recorded[1].url.path == "/v1/credits"


def test_rapidapi_headers_and_secondary_base_url():
    recorded: list[httpx.Request] = []
    transport = _recording_transport(recorded)

    with FloodCheckClient(rapidapi_key="test-rapid-key", transport=transport) as client:
        assert client.base_url == DEFAULT_RAPIDAPI_BASE_URL
        res = client.flood_zone(26.9298, -82.0454)
        assert res["ok"] is True

    req = recorded[0]
    assert str(req.url).startswith(DEFAULT_RAPIDAPI_BASE_URL + "/v1/flood-zone")
    assert req.headers["x-rapidapi-key"] == "test-rapid-key"
    assert req.headers["x-rapidapi-host"] == DEFAULT_RAPIDAPI_HOST
    assert "x-api-key" not in req.headers
    assert "x-web-app-secret" not in req.headers


def test_direct_railway_headers_and_default_base_url():
    recorded: list[httpx.Request] = []
    transport = _recording_transport(recorded)

    with FloodCheckClient(web_app_secret="test-app-secret", transport=transport) as client:
        assert client.base_url == DEFAULT_RAILWAY_BASE_URL
        client.health()

    req = recorded[0]
    assert str(req.url) == DEFAULT_RAILWAY_BASE_URL + "/health"
    assert req.headers["x-web-app-secret"] == "test-app-secret"
    assert "x-rapidapi-key" not in req.headers


def test_env_var_fallback(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FLOODCHECK_APP_SECRET", "env-secret")
    monkeypatch.setenv("FLOODCHECK_BASE_URL", "https://custom.example.com/")
    recorded: list[httpx.Request] = []
    transport = _recording_transport(recorded)

    with FloodCheckClient(transport=transport) as client:
        assert client.base_url == "https://custom.example.com"
        client.flood_zone_by_address("326 W Marion Ave, Punta Gorda, FL 33950")

    req = recorded[0]
    assert req.headers["x-web-app-secret"] == "env-secret"
    assert req.url.path == "/v1/flood-zone/by-address"
    assert req.url.params["address"] == "326 W Marion Ave, Punta Gorda, FL 33950"


def test_missing_credentials_raises(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("FLOODCHECK_API_KEY", raising=False)
    monkeypatch.delenv("FLOODCHECK_RAPIDAPI_KEY", raising=False)
    monkeypatch.delenv("FLOODCHECK_APP_SECRET", raising=False)
    with pytest.raises(ValueError, match="Authentication required"):
        FloodCheckClient()


def test_all_six_endpoints_and_geojson():
    recorded: list[httpx.Request] = []
    transport = _recording_transport(recorded, payload={"type": "Feature", "ok": True})

    with FloodCheckClient(api_key="k", transport=transport) as client:
        client.flood_zone(26.9, -82.0, format="geojson")
        client.flood_zone_by_address("123 Main St, Tampa, FL", format="geojson")
        client.storm_surge(lat=26.9, lon=-82.0, format="geojson")
        client.surge_depth(address="123 Main St, Tampa, FL", category=3, format="geojson")
        client.risk_summary(lat=26.9, lon=-82.0, format="geojson")
        client.batch_risk(
            [{"id": "1", "address": "326 W Marion Ave, Punta Gorda, FL 33950"}, {"id": "2", "lat": 26.9, "lon": -82.0}],
            format="geojson",
        )

    assert [r.url.path for r in recorded] == [
        "/v1/flood-zone",
        "/v1/flood-zone/by-address",
        "/v1/storm-surge",
        "/v1/surge-depth",
        "/v1/risk-summary",
        "/v1/risk-summary/batch",
    ]
    for r in recorded[:5]:
        assert r.method == "GET"
        assert r.url.params["format"] == "geojson"

    assert recorded[3].url.params["category"] == "3"
    batch_req = recorded[5]
    assert batch_req.method == "POST"
    body = json.loads(batch_req.content.decode())
    assert body["format"] == "geojson"
    assert len(body["items"]) == 2


def test_validation_errors():
    transport = _recording_transport([])
    with FloodCheckClient(api_key="k", transport=transport) as client:
        with pytest.raises(ValueError, match="lat must be"):
            client.flood_zone(95.0, -82.0)
        with pytest.raises(ValueError, match="Provide either address"):
            client.storm_surge()
        with pytest.raises(ValueError, match="category must be"):
            client.surge_depth(lat=26.9, lon=-82.0, category=6)
        with pytest.raises(ValueError, match="format must be"):
            client.risk_summary(lat=26.9, lon=-82.0, format="xml")  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="at least 1"):
            client.batch_risk([])
        with pytest.raises(ValueError, match="cannot exceed 100"):
            client.batch_risk([{"lat": 26.9, "lon": -82.0}] * 101)


def test_http_error_raises_floodcheck_error():
    recorded: list[httpx.Request] = []
    transport = _recording_transport(recorded, status_code=403, payload={"error": "Forbidden"})

    with FloodCheckClient(api_key="bad", transport=transport) as client:
        with pytest.raises(FloodCheckError) as exc_info:
            client.flood_zone(26.9, -82.0)
        assert exc_info.value.status_code == 403
        assert exc_info.value.body == {"error": "Forbidden"}


def test_async_client_all_endpoints():
    async def run():
        recorded: list[httpx.Request] = []
        transport = _recording_transport(recorded)

        async with AsyncFloodCheckClient(web_app_secret="sec", transport=transport) as client:
            await client.health()
            await client.flood_zone(26.9, -82.0)
            await client.flood_zone_by_address("123 Main St, Tampa, FL")
            await client.storm_surge(address="123 Main St, Tampa, FL")
            await client.surge_depth(lat=26.9, lon=-82.0, category=2, format="geojson")
            await client.risk_summary(lat=26.9, lon=-82.0)
            await client.batch_risk([{"id": "a", "lat": 26.9, "lon": -82.0}])

        assert [r.url.path for r in recorded] == [
            "/health",
            "/v1/flood-zone",
            "/v1/flood-zone/by-address",
            "/v1/storm-surge",
            "/v1/surge-depth",
            "/v1/risk-summary",
            "/v1/risk-summary/batch",
        ]
        assert recorded[0].headers["x-web-app-secret"] == "sec"
        assert recorded[4].url.params["format"] == "geojson"

    asyncio.run(run())


def test_batch_risk_defaults_missing_ids():
    recorded: list[httpx.Request] = []
    transport = _recording_transport(recorded, payload={"results": []})

    with FloodCheckClient(api_key="k", transport=transport) as client:
        client.batch_risk(
            [
                {"address": "326 W Marion Ave, Punta Gorda, FL 33950"},
                {"id": "", "lat": 26.9, "lon": -82.0},
                {"id": "custom-3", "lat": 27.95, "lon": -82.45},
            ]
        )

    assert len(recorded) == 1
    body = json.loads(recorded[0].content.decode())
    assert [item["id"] for item in body["items"]] == ["1", "2", "custom-3"]

