import { describe, expect, it } from "vitest";
import { resourcePath } from "./routes.ts";

const SITE = "1978123456789012480";
const DEP = "1978123456789012481";

describe("resourcePath", () => {
  it.each([
    ["knowlens-site://usage", "/api/v1/sites/usage"],
    ["knowlens-site://plans", "/api/v1/sites/plans"],
    ["knowlens-site://sites", "/api/v1/sites"],
    ["knowlens-site://sites?cursor=", "/api/v1/sites"],
    [
      "knowlens-site://sites?cursor=a%2Fb&limit=20",
      "/api/v1/sites?cursor=a%2Fb&limit=20",
    ],
    [`knowlens-site://sites/${SITE}`, `/api/v1/sites/${SITE}`],
    [
      `knowlens-site://sites/${SITE}/deployments?cursor=x`,
      `/api/v1/sites/${SITE}/deployments?cursor=x`,
    ],
    [
      `knowlens-site://sites/${SITE}/deployments/${DEP}`,
      `/api/v1/sites/${SITE}/deployments/${DEP}`,
    ],
    [`knowlens-site://sites/${SITE}/cover`, `/api/v1/sites/${SITE}/cover`],
    [`knowlens-site://sites/${SITE}/analytics`, `/api/v1/sites/${SITE}/analytics`],
    [
      `knowlens-site://sites/${SITE}/analytics?range=30d`,
      `/api/v1/sites/${SITE}/analytics?range=30d`,
    ],
    [
      `knowlens-site://sites/analytics/pv24h?siteIds=${SITE},${DEP}`,
      `/api/v1/sites/analytics/pv24h?siteIds=${SITE}%2C${DEP}`,
    ],
    [
      `knowlens-site://sites/${SITE}/deployments/${DEP}/logs?offset=12`,
      `/api/v1/sites/${SITE}/deployments/${DEP}/logs?offset=12`,
    ],
  ])("maps %s", (uri, path) => {
    expect(resourcePath(uri)).toBe(path);
  });

  it.each([
    "knowlens-site://other",
    "https://sites/1",
    "knowlens-site://usage?cursor=1",
    "knowlens-site://plans?limit=1",
    "knowlens-site://plans/free",
    "knowlens-site://sites/abc",
    "knowlens-site://sites/0123",
    "knowlens-site://sites/1/deployments/2/logs/extra",
    "knowlens-site://sites/1/cover/2",
    "knowlens-site://sites/1/cover?offset=1",
    "knowlens-site://sites/1/settings",
    "knowlens-site://sites/1/deployments/2/logs?offset=-1",
    "knowlens-site://sites?limit=1e3",
    "knowlens-site://sites?cursor=a&cursor=b",
    "knowlens-site://sites/1/deployments/2?offset=1",
    "knowlens-site://user@sites",
    "knowlens-site://sites/..%2Fusage",
    "knowlens-site://sites/1/analytics?range=1y",
    "knowlens-site://sites/1/analytics?offset=1",
    "knowlens-site://sites/1/analytics/pages",
    "knowlens-site://sites/analytics",
    "knowlens-site://sites/analytics/pv24h?siteIds=1,abc",
    `knowlens-site://sites/analytics/pv24h?siteIds=${Array(21).fill("1").join(",")}`,
    "knowlens-site://sites/analytics/pv24h?range=24h",
    "not a uri",
  ])("rejects %s", (uri) => {
    expect(resourcePath(uri)).toBeUndefined();
  });
});
