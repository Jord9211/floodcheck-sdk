export type OutputFormat = "json" | "geojson";

export interface FloodCheckClientOptions {
  /** Direct FloodCheck API key (`X-API-Key`). Falls back to `FLOODCHECK_API_KEY` env var if available. */
  apiKey?: string;
  /** RapidAPI key (`X-RapidAPI-Key`). Falls back to `FLOODCHECK_RAPIDAPI_KEY` env var if available. */
  rapidapiKey?: string;
  /** RapidAPI host header (`X-RapidAPI-Host`). Defaults to `floodcheck-api-v1-1.p.rapidapi.com`. */
  rapidapiHost?: string;
  /** Direct Railway app secret (`X-Web-App-Secret`). Falls back to `FLOODCHECK_APP_SECRET` env var if available. */
  webAppSecret?: string;
  /** Override base URL. Defaults to `https://api.floodcheck.us`, RapidAPI gateway, or Railway origin based on auth mode. */
  baseUrl?: string;
  /** Request timeout in milliseconds. Defaults to 30000. */
  timeoutMs?: number;
  /** Allow creating a client without auth headers (e.g., local unauthenticated dev server). */
  allowUnauthenticated?: boolean;
  /** Optional custom fetch implementation (useful for testing or custom runtimes). */
  fetch?: typeof globalThis.fetch;
}

export interface FloodCheckMeta {
  version: string;
  cached: boolean;
  stale: boolean;
  sources_queried: string[];
  partial_failures: string[];
  latency_ms: number;
}

export interface GeoJsonFeature<P = Record<string, unknown>> {
  type: "Feature";
  geometry: {
    type: "Point";
    coordinates: [number, number];
  } | null;
  properties: P;
}

export interface GeoJsonFeatureCollection<P = Record<string, unknown>> {
  type: "FeatureCollection";
  features: Array<GeoJsonFeature<P>>;
  meta?: FloodCheckMeta;
}

export interface CoordinatesParams {
  lat: number;
  lon: number;
  format?: OutputFormat;
}

export interface AddressParams {
  address: string;
  format?: OutputFormat;
}

export type LocationParams =
  | { address: string; lat?: never; lon?: never; format?: OutputFormat }
  | { address?: never; lat: number; lon: number; format?: OutputFormat }
  | { address?: string; lat?: number; lon?: number; format?: OutputFormat };

export type SurgeDepthParams = LocationParams & {
  category?: 1 | 2 | 3 | 4 | 5;
};

export interface BatchRiskItem {
  id?: string;
  address?: string;
  lat?: number;
  lon?: number;
}

export interface BatchRiskParams {
  items: BatchRiskItem[];
  format?: OutputFormat;
}

export type FloodCheckPayload = Record<string, unknown>;
