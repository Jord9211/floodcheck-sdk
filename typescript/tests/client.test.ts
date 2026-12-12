import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  DEFAULT_API_BASE_URL,
  DEFAULT_RAILWAY_BASE_URL,
  DEFAULT_RAPIDAPI_BASE_URL,
  DEFAULT_RAPIDAPI_HOST,
  FloodCheckClient,
  FloodCheckError,
} from "../dist/index.js";

interface RecordedRequest {
  url: string;
  method: string;
  headers: Record<string, string>;
  body?: string;
}

function createMockFetch(
  recorded: RecordedRequest[],
  status = 200,
  responseBody: unknown = { ok: true }
): typeof globalThis.fetch {
  return async (input: string | URL | Request, init?: RequestInit): Promise<Response> => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    const rawHeaders = init?.headers ?? {};
    const normalizedHeaders: Record<string, string> = {};
    if (rawHeaders instanceof Headers) {
      rawHeaders.forEach((v, k) => {
        normalizedHeaders[k.toLowerCase()] = v;
      });
    } else if (Array.isArray(rawHeaders)) {
      for (const [k, v] of rawHeaders) {
        normalizedHeaders[k.toLowerCase()] = v;
      }
    } else {
      for (const [k, v] of Object.entries(rawHeaders)) {
        if (v !== undefined) normalizedHeaders[k.toLowerCase()] = String(v);
      }
    }

    recorded.push({
      url,
      method: init?.method ?? "GET",
      headers: normalizedHeaders,
      body: typeof init?.body === "string" ? init.body : undefined,
    });

    return new Response(JSON.stringify(responseBody), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  };
}

describe("FloodCheckClient (TypeScript SDK)", () => {
  it("uses direct api.floodcheck.us URL and X-API-Key header by default", async () => {
    const recorded: RecordedRequest[] = [];
    const client = new FloodCheckClient({
      apiKey: "fc_live_test_key",
      fetch: createMockFetch(recorded),
    });

    assert.equal(client.baseUrl, DEFAULT_API_BASE_URL);
    await client.floodZone({ lat: 26.9298, lon: -82.0454 });
    await client.credits();

    assert.equal(recorded.length, 2);
    assert.ok(recorded[0].url.startsWith(`${DEFAULT_API_BASE_URL}/v1/flood-zone?`));
    assert.equal(recorded[0].headers["x-api-key"], "fc_live_test_key");
    assert.equal(recorded[0].headers["x-rapidapi-key"], undefined);
    assert.equal(recorded[0].headers["x-web-app-secret"], undefined);
    assert.equal(recorded[1].url, `${DEFAULT_API_BASE_URL}/v1/credits`);
  });

  it("supports RapidAPI gateway URL and headers as secondary mode", async () => {
    const recorded: RecordedRequest[] = [];
    const client = new FloodCheckClient({
      rapidapiKey: "rapid-test-key",
      fetch: createMockFetch(recorded),
    });

    assert.equal(client.baseUrl, DEFAULT_RAPIDAPI_BASE_URL);
    await client.floodZone({ lat: 26.9298, lon: -82.0454 });

    assert.equal(recorded.length, 1);
    assert.ok(recorded[0].url.startsWith(`${DEFAULT_RAPIDAPI_BASE_URL}/v1/flood-zone?`));
    assert.equal(recorded[0].headers["x-rapidapi-key"], "rapid-test-key");
    assert.equal(recorded[0].headers["x-rapidapi-host"], DEFAULT_RAPIDAPI_HOST);
    assert.equal(recorded[0].headers["x-api-key"], undefined);
  });

  it("uses Direct Railway URL and X-Web-App-Secret header", async () => {
    const recorded: RecordedRequest[] = [];
    const client = new FloodCheckClient({
      webAppSecret: "railway-test-secret",
      fetch: createMockFetch(recorded),
    });

    assert.equal(client.baseUrl, DEFAULT_RAILWAY_BASE_URL);
    await client.health();

    assert.equal(recorded[0].url, `${DEFAULT_RAILWAY_BASE_URL}/health`);
    assert.equal(recorded[0].headers["x-web-app-secret"], "railway-test-secret");
    assert.equal(recorded[0].headers["x-rapidapi-key"], undefined);
  });

  it("throws when no credentials are configured", () => {
    const prevDirect = process.env.FLOODCHECK_API_KEY;
    const prevKey = process.env.FLOODCHECK_RAPIDAPI_KEY;
    const prevSecret = process.env.FLOODCHECK_APP_SECRET;
    delete process.env.FLOODCHECK_API_KEY;
    delete process.env.FLOODCHECK_RAPIDAPI_KEY;
    delete process.env.FLOODCHECK_APP_SECRET;
    try {
      assert.throws(() => new FloodCheckClient(), /Authentication required/);
    } finally {
      if (prevDirect !== undefined) process.env.FLOODCHECK_API_KEY = prevDirect;
      if (prevKey !== undefined) process.env.FLOODCHECK_RAPIDAPI_KEY = prevKey;
      if (prevSecret !== undefined) process.env.FLOODCHECK_APP_SECRET = prevSecret;
    }
  });

  it("calls all 6 endpoints and passes format=geojson", async () => {
    const recorded: RecordedRequest[] = [];
    const client = new FloodCheckClient({
      apiKey: "k",
      fetch: createMockFetch(recorded, 200, { type: "Feature", ok: true }),
    });

    await client.floodZone({ lat: 26.9, lon: -82.0, format: "geojson" });
    await client.floodZoneByAddress({ address: "326 W Marion Ave, Punta Gorda, FL 33950", format: "geojson" });
    await client.stormSurge({ lat: 26.9, lon: -82.0, format: "geojson" });
    await client.surgeDepth({ address: "326 W Marion Ave, Punta Gorda, FL 33950", category: 3, format: "geojson" });
    await client.riskSummary({ lat: 26.9, lon: -82.0, format: "geojson" });
    await client.batchRisk({
      items: [
        { id: "1", address: "326 W Marion Ave, Punta Gorda, FL 33950" },
        { id: "2", lat: 26.9, lon: -82.0 },
      ],
      format: "geojson",
    });

    const paths = recorded.map((r) => new URL(r.url).pathname);
    assert.deepEqual(paths, [
      "/v1/flood-zone",
      "/v1/flood-zone/by-address",
      "/v1/storm-surge",
      "/v1/surge-depth",
      "/v1/risk-summary",
      "/v1/risk-summary/batch",
    ]);

    for (const r of recorded.slice(0, 5)) {
      assert.equal(r.method, "GET");
      assert.equal(new URL(r.url).searchParams.get("format"), "geojson");
    }
    assert.equal(new URL(recorded[3].url).searchParams.get("category"), "3");

    const batchReq = recorded[5];
    assert.equal(batchReq.method, "POST");
    const body = JSON.parse(batchReq.body ?? "{}") as { format: string; items: unknown[] };
    assert.equal(body.format, "geojson");
    assert.equal(body.items.length, 2);
  });

  it("validates inputs locally before sending requests", async () => {
    const recorded: RecordedRequest[] = [];
    const client = new FloodCheckClient({
      apiKey: "k",
      fetch: createMockFetch(recorded),
    });

    await assert.rejects(() => client.floodZone({ lat: 95, lon: -82 }), /lat must be/);
    await assert.rejects(() => client.stormSurge({}), /Provide either address/);
    await assert.rejects(() => client.surgeDepth({ lat: 26.9, lon: -82.0, category: 6 as 5 }), /category must be/);
    await assert.rejects(() => client.batchRisk({ items: [] }), /at least 1/);
    await assert.rejects(
      () => client.batchRisk({ items: Array.from({ length: 101 }, () => ({ lat: 26.9, lon: -82.0 })) }),
      /cannot exceed 100/
    );
    assert.equal(recorded.length, 0);
  });

  it("throws FloodCheckError on non-2xx API responses", async () => {
    const recorded: RecordedRequest[] = [];
    const client = new FloodCheckClient({
      apiKey: "bad",
      fetch: createMockFetch(recorded, 403, { error: "Forbidden" }),
    });

    await assert.rejects(
      () => client.floodZone({ lat: 26.9, lon: -82.0 }),
      (err: unknown) => {
        if (!(err instanceof FloodCheckError)) {
          assert.fail("Expected FloodCheckError");
        }
        assert.equal(err.statusCode, 403);
        assert.deepEqual(err.body, { error: "Forbidden" });
        return true;
      }
    );
  });

  it("defaults missing or empty batch item ids to 1-based string indices", async () => {
    const recorded: RecordedRequest[] = [];
    const client = new FloodCheckClient({
      apiKey: "k",
      fetch: createMockFetch(recorded, 200, { results: [] }),
    });

    await client.batchRisk({
      items: [
        { address: "326 W Marion Ave, Punta Gorda, FL 33950" },
        { id: "", lat: 26.9, lon: -82.0 },
        { id: "custom-3", lat: 27.95, lon: -82.45 },
      ],
    });

    assert.equal(recorded.length, 1);
    const body = JSON.parse(recorded[0].body ?? "{}") as {
      items: Array<{ id?: string }>;
    };
    assert.equal(body.items[0].id, "1");
    assert.equal(body.items[1].id, "2");
    assert.equal(body.items[2].id, "custom-3");
  });
});
