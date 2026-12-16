import { describe, expect, it } from "vitest";
import { clientIpHeaders } from "./client-ip";

const h = (init: Record<string, string>) => new Headers(init);

describe("clientIpHeaders", () => {
  it("sends nothing without a secret", () =>
    expect(clientIpHeaders(h({ "x-forwarded-for": "1.2.3.4" }), undefined)).toEqual({}));
  it("sends nothing without request headers", () => expect(clientIpHeaders(undefined, "s")).toEqual({}));
  it("uses the first x-forwarded-for entry", () =>
    expect(clientIpHeaders(h({ "x-forwarded-for": " 1.2.3.4 , 10.0.0.1" }), "s")).toEqual({
      "X-F1-Client-IP": "1.2.3.4",
      "X-F1-Proxy-Secret": "s",
    }));
  it("falls back to x-real-ip", () =>
    expect(clientIpHeaders(h({ "x-real-ip": "5.6.7.8" }), "s")).toEqual({
      "X-F1-Client-IP": "5.6.7.8",
      "X-F1-Proxy-Secret": "s",
    }));
  it("sends nothing when the ip is unknown", () => expect(clientIpHeaders(h({}), "s")).toEqual({}));
});
