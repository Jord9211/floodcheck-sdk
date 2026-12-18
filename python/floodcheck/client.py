"""Sync and async httpx clients for FloodCheck API v3.0."""

from __future__ import annotations

import os
from typing import Any, Literal, Sequence

import httpx

DEFAULT_API_BASE_URL = "https://api.floodcheck.us"
DEFAULT_RAPIDAPI_BASE_URL = "https://floodcheck-api-v1-1.p.rapidapi.com"
DEFAULT_RAPIDAPI_HOST = "floodcheck-api-v1-1.p.rapidapi.com"
DEFAULT_ORIGIN_BASE_URL = "https://floodcheck-api-89853981163.us-east4.run.app"
DEFAULT_RAILWAY_BASE_URL = DEFAULT_ORIGIN_BASE_URL

OutputFormat = Literal["json", "geojson"]


class FloodCheckError(Exception):
    """Raised when the FloodCheck API returns a non-2xx HTTP status."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        body: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body


def _resolve_config(
    *,
    api_key: str | None,
    rapidapi_key: str | None,
    rapidapi_host: str | None,
    web_app_secret: str | None,
    base_url: str | None,
    allow_unauthenticated: bool,
) -> tuple[str, dict[str, str]]:
    resolved_api_key = api_key if api_key is not None else os.getenv("FLOODCHECK_API_KEY")
    resolved_rapidapi_key = (
        rapidapi_key if rapidapi_key is not None else os.getenv("FLOODCHECK_RAPIDAPI_KEY")
    )
    resolved_secret = web_app_secret if web_app_secret is not None else os.getenv("FLOODCHECK_APP_SECRET")
    resolved_host = rapidapi_host or os.getenv("FLOODCHECK_RAPIDAPI_HOST") or DEFAULT_RAPIDAPI_HOST
    env_base_url = os.getenv("FLOODCHECK_BASE_URL")

    headers: dict[str, str] = {"Accept": "application/json"}

    if resolved_api_key:
        headers["X-API-Key"] = resolved_api_key
        resolved_base = base_url or env_base_url or DEFAULT_API_BASE_URL
    elif resolved_rapidapi_key:
        headers["X-RapidAPI-Key"] = resolved_rapidapi_key
        headers["X-RapidAPI-Host"] = resolved_host
        resolved_base = base_url or env_base_url or DEFAULT_RAPIDAPI_BASE_URL
    elif resolved_secret:
        headers["X-Web-App-Secret"] = resolved_secret
        resolved_base = base_url or env_base_url or DEFAULT_ORIGIN_BASE_URL
    elif allow_unauthenticated:
        resolved_base = base_url or env_base_url or DEFAULT_API_BASE_URL
    else:
        raise ValueError(
            "Authentication required: provide api_key (direct https://api.floodcheck.us), "
            "rapidapi_key (RapidAPI), or web_app_secret (direct Cloud Run origin), "
            "or set FLOODCHECK_API_KEY / FLOODCHECK_RAPIDAPI_KEY / FLOODCHECK_APP_SECRET."
        )

    return resolved_base.rstrip("/"), headers


def _validate_format(fmt: str) -> str:
    if fmt not in ("json", "geojson"):
        raise ValueError(f"format must be 'json' or 'geojson', got {fmt!r}")
    return fmt


def _validate_coords(lat: float, lon: float) -> None:
    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"lat must be between -90 and 90, got {lat!r}")
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"lon must be between -180 and 180, got {lon!r}")


def _validate_location_params(
    *,
    address: str | None,
    lat: float | None,
    lon: float | None,
) -> dict[str, Any]:
    params: dict[str, Any] = {}
    if address is not None:
        stripped = address.strip()
        if len(stripped) < 5:
            raise ValueError("address must be at least 5 characters long")
        params["address"] = stripped
        return params
    if lat is not None and lon is not None:
        _validate_coords(lat, lon)
        params["lat"] = lat
        params["lon"] = lon
        return params
    raise ValueError("Provide either address, or both lat and lon.")


def _validate_category(category: int | None) -> None:
    if category is not None and not (1 <= category <= 5):
        raise ValueError(f"category must be between 1 and 5, got {category!r}")


def _validate_batch_items(items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    item_list = list(items)
    if not item_list:
        raise ValueError("items must contain at least 1 entry")
    if len(item_list) > 100:
        raise ValueError(f"items cannot exceed 100 entries per request (got {len(item_list)})")
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(item_list):
        if not isinstance(item, dict):
            raise ValueError(f"items[{idx}] must be a dict")
        has_addr = isinstance(item.get("address"), str) and len(item["address"].strip()) >= 5
        has_coords = item.get("lat") is not None and item.get("lon") is not None
        if not (has_addr or has_coords):
            raise ValueError(f"items[{idx}] must include 'address' (>=5 chars) or both 'lat' and 'lon'")
        if has_coords:
            _validate_coords(float(item["lat"]), float(item["lon"]))
        raw_id = item.get("id")
        item_id = str(idx + 1) if raw_id is None or raw_id == "" else raw_id
        normalized.append({**item, "id": item_id})
    return normalized


def _parse_response(response: httpx.Response) -> dict[str, Any]:
    content_type = response.headers.get("content-type", "")
    body: Any
    if "json" in content_type or response.text.lstrip().startswith(("{", "[")):
        try:
            body = response.json()
        except ValueError:
            body = response.text
    else:
        body = response.text

    if response.is_error:
        detail = None
        if isinstance(body, dict):
            detail = body.get("detail") or body.get("error") or body.get("message")
        msg = f"FloodCheck API error {response.status_code}: {detail or response.reason_phrase}"
        raise FloodCheckError(msg, status_code=response.status_code, body=body)

    if not isinstance(body, dict):
        raise FloodCheckError(
            "Unexpected non-object response from FloodCheck API",
            status_code=response.status_code,
            body=body,
        )
    return body


class FloodCheckClient:
    """Synchronous FloodCheck API v3.0 client."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        rapidapi_key: str | None = None,
        rapidapi_host: str | None = None,
        web_app_secret: str | None = None,
        base_url: str | None = None,
        timeout: float = 30.0,
        allow_unauthenticated: bool = False,
        transport: httpx.BaseTransport | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        resolved_base, headers = _resolve_config(
            api_key=api_key,
            rapidapi_key=rapidapi_key,
            rapidapi_host=rapidapi_host,
            web_app_secret=web_app_secret,
            base_url=base_url,
            allow_unauthenticated=allow_unauthenticated,
        )
        self.base_url = resolved_base
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=resolved_base,
            headers=headers,
            timeout=timeout,
            transport=transport,
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> FloodCheckClient:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def health(self) -> dict[str, Any]:
        return _parse_response(self._client.get("/health"))

    def credits(self) -> dict[str, Any]:
        return _parse_response(self._client.get("/v1/credits"))

    def flood_zone(
        self,
        lat: float,
        lon: float,
        *,
        format: OutputFormat = "json",
    ) -> dict[str, Any]:
        _validate_coords(lat, lon)
        fmt = _validate_format(format)
        params: dict[str, Any] = {"lat": lat, "lon": lon}
        if fmt == "geojson":
            params["format"] = "geojson"
        return _parse_response(self._client.get("/v1/flood-zone", params=params))

    def flood_zone_by_address(
        self,
        address: str,
        *,
        format: OutputFormat = "json",
    ) -> dict[str, Any]:
        stripped = address.strip()
        if len(stripped) < 5:
            raise ValueError("address must be at least 5 characters long")
        fmt = _validate_format(format)
        params: dict[str, Any] = {"address": stripped}
        if fmt == "geojson":
            params["format"] = "geojson"
        return _parse_response(self._client.get("/v1/flood-zone/by-address", params=params))

    def storm_surge(
        self,
        *,
        address: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        format: OutputFormat = "json",
    ) -> dict[str, Any]:
        params = _validate_location_params(address=address, lat=lat, lon=lon)
        if _validate_format(format) == "geojson":
            params["format"] = "geojson"
        return _parse_response(self._client.get("/v1/storm-surge", params=params))

    def surge_depth(
        self,
        *,
        address: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        category: int | None = None,
        format: OutputFormat = "json",
    ) -> dict[str, Any]:
        params = _validate_location_params(address=address, lat=lat, lon=lon)
        _validate_category(category)
        if category is not None:
            params["category"] = category
        if _validate_format(format) == "geojson":
            params["format"] = "geojson"
        return _parse_response(self._client.get("/v1/surge-depth", params=params))

    def risk_summary(
        self,
        *,
        address: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        format: OutputFormat = "json",
    ) -> dict[str, Any]:
        params = _validate_location_params(address=address, lat=lat, lon=lon)
        if _validate_format(format) == "geojson":
            params["format"] = "geojson"
        return _parse_response(self._client.get("/v1/risk-summary", params=params))

    def batch_risk(
        self,
        items: Sequence[dict[str, Any]],
        *,
        format: OutputFormat = "json",
    ) -> dict[str, Any]:
        validated_items = _validate_batch_items(items)
        fmt = _validate_format(format)
        payload = {"items": validated_items, "format": fmt}
        return _parse_response(self._client.post("/v1/risk-summary/batch", json=payload))


class AsyncFloodCheckClient:
    """Asynchronous FloodCheck API v3.0 client."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        rapidapi_key: str | None = None,
        rapidapi_host: str | None = None,
        web_app_secret: str | None = None,
        base_url: str | None = None,
        timeout: float = 30.0,
        allow_unauthenticated: bool = False,
        transport: httpx.AsyncBaseTransport | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        resolved_base, headers = _resolve_config(
            api_key=api_key,
            rapidapi_key=rapidapi_key,
            rapidapi_host=rapidapi_host,
            web_app_secret=web_app_secret,
            base_url=base_url,
            allow_unauthenticated=allow_unauthenticated,
        )
        self.base_url = resolved_base
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=resolved_base,
            headers=headers,
            timeout=timeout,
            transport=transport,
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def __aenter__(self) -> AsyncFloodCheckClient:
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.aclose()

    async def health(self) -> dict[str, Any]:
        return _parse_response(await self._client.get("/health"))

    async def credits(self) -> dict[str, Any]:
        return _parse_response(await self._client.get("/v1/credits"))

    async def flood_zone(
        self,
        lat: float,
        lon: float,
        *,
        format: OutputFormat = "json",
    ) -> dict[str, Any]:
        _validate_coords(lat, lon)
        fmt = _validate_format(format)
        params: dict[str, Any] = {"lat": lat, "lon": lon}
        if fmt == "geojson":
            params["format"] = "geojson"
        return _parse_response(await self._client.get("/v1/flood-zone", params=params))

    async def flood_zone_by_address(
        self,
        address: str,
        *,
        format: OutputFormat = "json",
    ) -> dict[str, Any]:
        stripped = address.strip()
        if len(stripped) < 5:
            raise ValueError("address must be at least 5 characters long")
        fmt = _validate_format(format)
        params: dict[str, Any] = {"address": stripped}
        if fmt == "geojson":
            params["format"] = "geojson"
        return _parse_response(await self._client.get("/v1/flood-zone/by-address", params=params))

    async def storm_surge(
        self,
        *,
        address: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        format: OutputFormat = "json",
    ) -> dict[str, Any]:
        params = _validate_location_params(address=address, lat=lat, lon=lon)
        if _validate_format(format) == "geojson":
            params["format"] = "geojson"
        return _parse_response(await self._client.get("/v1/storm-surge", params=params))

    async def surge_depth(
        self,
        *,
        address: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        category: int | None = None,
        format: OutputFormat = "json",
    ) -> dict[str, Any]:
        params = _validate_location_params(address=address, lat=lat, lon=lon)
        _validate_category(category)
        if category is not None:
            params["category"] = category
        if _validate_format(format) == "geojson":
            params["format"] = "geojson"
        return _parse_response(await self._client.get("/v1/surge-depth", params=params))

    async def risk_summary(
        self,
        *,
        address: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        format: OutputFormat = "json",
    ) -> dict[str, Any]:
        params = _validate_location_params(address=address, lat=lat, lon=lon)
        if _validate_format(format) == "geojson":
            params["format"] = "geojson"
        return _parse_response(await self._client.get("/v1/risk-summary", params=params))

    async def batch_risk(
        self,
        items: Sequence[dict[str, Any]],
        *,
        format: OutputFormat = "json",
    ) -> dict[str, Any]:
        validated_items = _validate_batch_items(items)
        fmt = _validate_format(format)
        payload = {"items": validated_items, "format": fmt}
        return _parse_response(await self._client.post("/v1/risk-summary/batch", json=payload))
