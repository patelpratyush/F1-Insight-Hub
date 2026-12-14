/* global importScripts, isSameOrigin */
importScripts("/sw-utils.js");

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = {};
  }
  const title = typeof data.title === "string" ? data.title : "F1 Insight Hub";
  event.waitUntil(
    self.registration.showNotification(title, {
      body: typeof data.body === "string" ? data.body : "",
      icon: "/icons/icon-192.png",
      data: { url: data.url },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const raw = event.notification.data && event.notification.data.url;
  // Push payloads are untrusted: never open another origin or a javascript: url.
  const url = isSameOrigin(raw, self.location.origin) ? new URL(raw, self.location.origin).href : "/";
  event.waitUntil(self.clients.openWindow(url));
});
