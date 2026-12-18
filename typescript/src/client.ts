import type {
  AddressParams,
  BatchRiskItem,
  BatchRiskParams,
  CoordinatesParams,
  FloodCheckClientOptions,
  FloodCheckPayload,
  LocationParams,
  OutputFormat,
  SurgeDepthParams,
} from "./types.js";

export const DEFAULT_API_BASE_URL = "https://api.floodcheck.us";
export const DEFAULT_RAPIDAPI_BASE_URL = "https://floodcheck-api-v1-1.p.rapidapi.com";
export const DEFAULT_RAPIDAPI_HOST = "floodcheck-api-v1-1.p.rapidapi.com";
export const DEFAULT_ORIGIN_BASE_URL = "https://floodcheck-api-89853981163.us-east4.run.app";
/** @deprecated Use DEFAULT_ORIGIN_BASE_URL (now hosted on Google Cloud Run). */
export const DEFAULT_RAILWAY_BASE_URL = DEFAULT_ORIGIN_BASE_URL;

export class FloodCheckError extends Error {
  readonly statusCode?: number;
  readonly body?: unknown;

  constructor(message: string, options?: { statusCode?: number; body?: unknown }) {
    super(message);
    this.name = "FloodCheckError";
    this.statusCode = options?.statusCode;
    this.body = options?.body;
  }
}

function readEnv(name: string): string | undefined {
  if (typeof process !== "undefined" && process.env) {
    const val = process.env[name];
    return val && val.trim().length > 0 ? val.trim() : undefined;
  }
  return undefined;
}

function validateFormat(format: OutputFormat | undefined): OutputFormat {
  const fmt = format ?? "json";
  if (fmt !== "json" && fmt !== "geojson") {
    throw new Error(`format must be "json" or "geojson", received ${String(fmt)}`);
  }
  return fmt;
}

function validateCoords(lat: number, lon: number): void {
  if (typeof lat !== "number" || Number.isNaN(lat) || lat < -90 || lat > 90) {
    throw new Error(`lat must be a number between -90 and 90, received ${String(lat)}`);
  }
  if (typeof lon !== "number" || Number.isNaN(lon) || lon < -180 || lon > 180) {
    throw new Error(`lon must be a number between -180 and 180, received ${String(lon)}`);
  }
}

function resolveLocationQuery(params: LocationParams): URLSearchParams {
  const qs = new URLSearchParams();
  if (params.address !== undefined) {
    const trimmed = params.address.trim();
    if (trimmed.length < 5) {
      throw new Error("address must be at least 5 characters long");
    }
    qs.set("address", trimmed);
    return qs;
  }
  if (params.lat !== undefined && params.lon !== undefined) {
    validateCoords(params.lat, params.lon);
    qs.set("lat", String(params.lat));
    qs.set("lon", String(params.lon));
    return qs;
  }
  throw new Error("Provide either address, or both lat and lon.");
}

function validateBatchItems(items: BatchRiskItem[]): BatchRiskItem[] {
  if (!Array.isArray(items) || items.length === 0) {
    throw new Error("items must contain at least 1 entry");
  }
  if (items.length > 100) {
    throw new Error(`items cannot exceed 100 entries per request (received ${items.length})`);
  }
  return items.map((item, idx) => {
    if (!item || typeof item !== "object") {
      throw new Error(`items[${idx}] must be an object`);
    }
    const hasAddress = typeof item.address === "string" && item.address.trim().length >= 5;
    const hasCoords = item.lat !== undefined && item.lon !== undefined;
    if (!hasAddress && !hasCoords) {
      throw new Error(`items[${idx}] must provide address (>=5 chars) or both lat and lon`);
    }
    if (hasCoords) {
      validateCoords(item.lat as number, item.lon as number);
    }
    const rawId = item.id as string | number | null | undefined;
    const id = rawId === undefined || rawId === null || rawId === "" ? String(idx + 1) : String(rawId);
    return { ...item, id };
  });
}

export class FloodCheckClient {
  readonly baseUrl: string;
  private readonly headers: Record<string, string>;
  private readonly timeoutMs: number;
  private readonly fetchImpl: typeof globalThis.fetch;

  constructor(options: FloodCheckClientOptions = {}) {
    const apiKey = options.apiKey ?? readEnv("FLOODCHECK_API_KEY");
    const rapidapiKey = options.rapidapiKey ?? readEnv("FLOODCHECK_RAPIDAPI_KEY");
    const webAppSecret = options.webAppSecret ?? readEnv("FLOODCHECK_APP_SECRET");
    const rapidapiHost = options.rapidapiHost ?? readEnv("FLOODCHECK_RAPIDAPI_HOST") ?? DEFAULT_RAPIDAPI_HOST;
    const envBaseUrl = readEnv("FLOODCHECK_BASE_URL");

    const headers: Record<string, string> = {
      Accept: "application/json",
    };

    let resolvedBase: string;
    if (apiKey) {
      headers["X-API-Key"] = apiKey;
      resolvedBase = options.baseUrl ?? envBaseUrl ?? DEFAULT_API_BASE_URL;
    } else if (rapidapiKey) {
      headers["X-RapidAPI-Key"] = rapidapiKey;
      headers["X-RapidAPI-Host"] = rapidapiHost;
      resolvedBase = options.baseUrl ?? envBaseUrl ?? DEFAULT_RAPIDAPI_BASE_URL;
    } else if (webAppSecret) {
      headers["X-Web-App-Secret"] = webAppSecret;
      resolvedBase = options.baseUrl ?? envBaseUrl ?? DEFAULT_ORIGIN_BASE_URL;
    } else if (options.allowUnauthenticated) {
      resolvedBase = options.baseUrl ?? envBaseUrl ?? DEFAULT_API_BASE_URL;
    } else {
      throw new Error(
        "Authentication required: pass apiKey (direct https://api.floodcheck.us), rapidapiKey (RapidAPI), or webAppSecret (direct Cloud Run origin), or set FLOODCHECK_API_KEY / FLOODCHECK_RAPIDAPI_KEY / FLOODCHECK_APP_SECRET."
      );
    }

    this.baseUrl = resolvedBase.replace(/\/+$/, "");
    this.headers = headers;
    this.timeoutMs = options.timeoutMs ?? 30_000;
    this.fetchImpl = options.fetch ?? globalThis.fetch;
  }

  private async request(
    method: "GET" | "POST",
    path: string,
    options?: { query?: URLSearchParams; body?: unknown }
  ): Promise<FloodCheckPayload> {
    const queryString = options?.query ? options.query.toString() : "";
    const url = `${this.baseUrl}${path}${queryString ? `?${queryString}` : ""}`;

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);

    try {
      const reqHeaders: Record<string, string> = { ...this.headers };
      let bodyStr: string | undefined;
      if (options?.body !== undefined) {
        reqHeaders["Content-Type"] = "application/json";
        bodyStr = JSON.stringify(options.body);
      }

      const res = await this.fetchImpl(url, {
        method,
        headers: reqHeaders,
        body: bodyStr,
        signal: controller.signal,
      });

      const rawText = await res.text();
      let parsed: unknown = rawText;
      if (rawText.trim().length > 0) {
        try {
          parsed = JSON.parse(rawText);
        } catch {
          parsed = rawText;
        }
      }

      if (!res.ok) {
        const msgDetail =
          parsed && typeof parsed === "object"
            ? (parsed as Record<string, unknown>).detail ??
              (parsed as Record<string, unknown>).error ??
              (parsed as Record<string, unknown>).message
            : undefined;
        throw new FloodCheckError(
          `FloodCheck API error ${res.status}: ${String(msgDetail ?? res.statusText)}`,
          { statusCode: res.status, body: parsed }
        );
      }

      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new FloodCheckError("Unexpected non-object response from FloodCheck API", {
          statusCode: res.status,
          body: parsed,
        });
      }
      return parsed as FloodCheckPayload;
    } finally {
      clearTimeout(timer);
    }
  }

  async health(): Promise<FloodCheckPayload> {
    return this.request("GET", "/health");
  }

  async credits(): Promise<FloodCheckPayload> {
    return this.request("GET", "/v1/credits");
  }

  async floodZone(params: CoordinatesParams): Promise<FloodCheckPayload> {
    validateCoords(params.lat, params.lon);
    const fmt = validateFormat(params.format);
    const query = new URLSearchParams({
      lat: String(params.lat),
      lon: String(params.lon),
    });
    if (fmt === "geojson") {
      query.set("format", "geojson");
    }
    return this.request("GET", "/v1/flood-zone", { query });
  }

  async floodZoneByAddress(params: AddressParams): Promise<FloodCheckPayload> {
    const trimmed = params.address.trim();
    if (trimmed.length < 5) {
      throw new Error("address must be at least 5 characters long");
    }
    const fmt = validateFormat(params.format);
    const query = new URLSearchParams({ address: trimmed });
    if (fmt === "geojson") {
      query.set("format", "geojson");
    }
    return this.request("GET", "/v1/flood-zone/by-address", { query });
  }

  async stormSurge(params: LocationParams): Promise<FloodCheckPayload> {
    const query = resolveLocationQuery(params);
    if (validateFormat(params.format) === "geojson") {
      query.set("format", "geojson");
    }
    return this.request("GET", "/v1/storm-surge", { query });
  }

  async surgeDepth(params: SurgeDepthParams): Promise<FloodCheckPayload> {
    const query = resolveLocationQuery(params);
    if (params.category !== undefined) {
      if (!Number.isInteger(params.category) || params.category < 1 || params.category > 5) {
        throw new Error(`category must be an integer between 1 and 5, received ${String(params.category)}`);
      }
      query.set("category", String(params.category));
    }
    if (validateFormat(params.format) === "geojson") {
      query.set("format", "geojson");
    }
    return this.request("GET", "/v1/surge-depth", { query });
  }

  async riskSummary(params: LocationParams): Promise<FloodCheckPayload> {
    const query = resolveLocationQuery(params);
    if (validateFormat(params.format) === "geojson") {
      query.set("format", "geojson");
    }
    return this.request("GET", "/v1/risk-summary", { query });
  }

  async batchRisk(params: BatchRiskParams): Promise<FloodCheckPayload> {
    const items = validateBatchItems(params.items);
    const format = validateFormat(params.format);
    return this.request("POST", "/v1/risk-summary/batch", {
      body: { items, format },
    });
  }
}
