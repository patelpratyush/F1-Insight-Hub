import { afterEach, describe, expect, it, vi } from "vitest";
import { subscribeToPush, urlBase64ToUint8Array } from "./push";

afterEach(() => {
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "serviceWorker");
});

describe("urlBase64ToUint8Array", () => {
  it("decodes url-safe base64 without padding", () => {
    // "-_8" is url-safe for "+/8" -> bytes 0xfb 0xff
    expect(Array.from(urlBase64ToUint8Array("-_8"))).toEqual([0xfb, 0xff]);
    expect(Array.from(urlBase64ToUint8Array("AQID"))).toEqual([1, 2, 3]);
  });
});

describe("subscribeToPush", () => {
  it("is unsupported without service workers", async () => {
    expect(await subscribeToPush("AQID")).toEqual({ status: "unsupported" });
  });

  it("returns denied and never subscribes when permission is refused", async () => {
    const subscribe = vi.fn();
    const register = vi.fn().mockResolvedValue({});
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: { register, ready: Promise.resolve({ pushManager: { subscribe } }) },
    });
    vi.stubGlobal("PushManager", function PushManager() {});
    vi.stubGlobal("Notification", { requestPermission: vi.fn().mockResolvedValue("denied") });
    expect(await subscribeToPush("AQID")).toEqual({ status: "denied" });
    expect(subscribe).not.toHaveBeenCalled();
  });

  it("subscribes with the vapid key when granted", async () => {
    const json = { endpoint: "https://push.example/x", keys: { p256dh: "p", auth: "a" } };
    const subscribe = vi.fn().mockResolvedValue({ toJSON: () => json });
    const register = vi.fn().mockResolvedValue({});
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: { register, ready: Promise.resolve({ pushManager: { subscribe } }) },
    });
    vi.stubGlobal("PushManager", function PushManager() {});
    vi.stubGlobal("Notification", { requestPermission: vi.fn().mockResolvedValue("granted") });
    expect(await subscribeToPush("AQID")).toEqual({ status: "granted", subscription: json });
    expect(register).toHaveBeenCalledWith("/sw.js");
    expect(subscribe).toHaveBeenCalledWith({ userVisibleOnly: true, applicationServerKey: new Uint8Array([1, 2, 3]) });
  });
});
