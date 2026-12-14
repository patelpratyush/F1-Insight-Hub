export type PushResult =
  | { status: "granted"; subscription: PushSubscriptionJSON }
  | { status: "denied" }
  | { status: "unsupported" };

export function urlBase64ToUint8Array(s: string): Uint8Array<ArrayBuffer> {
  const b64 = (s + "=".repeat((4 - (s.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
}

/** Call only from a click handler: browsers ignore permission prompts without a user gesture. */
export async function subscribeToPush(vapidKey: string): Promise<PushResult> {
  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
    return { status: "unsupported" };
  }
  // Ask first, before any other await, so Safari still sees the user gesture.
  const permission = await Notification.requestPermission();
  if (permission !== "granted") return { status: "denied" };
  await navigator.serviceWorker.register("/sw.js");
  const registration = await navigator.serviceWorker.ready;
  const subscription = await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(vapidKey),
  });
  return { status: "granted", subscription: subscription.toJSON() };
}
