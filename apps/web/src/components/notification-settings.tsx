"use client";
import { useMemo, useState, useSyncExternalStore } from "react";
import type { components } from "@f1/contract";
import { Button, Card } from "@f1/ui";
import { saveNotificationPrefs, savePushSubscription } from "@/lib/actions";
import { subscribeToPush } from "@/lib/push";

type Prefs = components["schemas"]["NotificationPrefsOut"];

const TOPICS: { key: string; label: string; soon?: true }[] = [
  { key: "session_starting", label: "Session starting" },
  { key: "race_results", label: "Race results" },
  { key: "favorite_driver_news", label: "News about favorite drivers" },
  { key: "fantasy_lock_reminder", label: "Fantasy lock reminder", soon: true },
  { key: "fantasy_scored", label: "Fantasy scores", soon: true },
  { key: "prediction_published", label: "New predictions", soon: true },
];

const PUSH_MESSAGES = {
  denied: "Notifications are blocked for this site. Allow them in your browser settings, then try again.",
  unsupported: "This browser doesn't support push notifications.",
};

const noopSubscribe = () => () => {};

export function NotificationSettings({ initial, vapidKey }: { initial: Prefs; vapidKey: string | null }) {
  const [emailEnabled, setEmailEnabled] = useState(initial.email_enabled && initial.email_available);
  const [pushEnabled, setPushEnabled] = useState(initial.push_enabled);
  const [topics, setTopics] = useState(initial.topics);
  // "UTC" is the API default for users who never saved: show the browser's zone instead.
  const [chosenZone, setTimezone] = useState(initial.timezone === "UTC" ? null : initial.timezone);
  const [quietStart, setQuietStart] = useState(initial.quiet_start ?? "");
  const [quietEnd, setQuietEnd] = useState(initial.quiet_end ?? "");
  const [urgent, setUrgent] = useState(initial.urgent_override);
  const [status, setStatus] = useState<{ error: boolean; text: string } | null>(null);
  const [pushStatus, setPushStatus] = useState<string | null>(null);
  const pushAvailable = initial.push_available && vapidKey !== null;

  // Browser zone is client-only (null during SSR), so server and client HTML match on hydration.
  const browserZone = useSyncExternalStore(noopSubscribe, () => Intl.DateTimeFormat().resolvedOptions().timeZone, () => null);
  const timezone = chosenZone ?? browserZone ?? initial.timezone;
  const zones = useMemo(() => {
    if (browserZone === null) return [timezone];
    const all = typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : [];
    return [...new Set(["UTC", timezone, browserZone, ...all])].sort();
  }, [browserZone, timezone]);

  async function enablePush() {
    if (!vapidKey) return;
    setPushStatus(null);
    const res = await subscribeToPush(vapidKey);
    if (res.status !== "granted") return setPushStatus(PUSH_MESSAGES[res.status]);
    const saved = await savePushSubscription(res.subscription);
    if (!saved.ok) return setPushStatus(saved.error);
    setPushEnabled(true);
    setPushStatus("Push is enabled on this device. Save to keep push notifications on.");
  }

  async function save() {
    setStatus(null);
    if (Boolean(quietStart) !== Boolean(quietEnd)) {
      return setStatus({ error: true, text: "Set both quiet hours start and end, or leave both empty." });
    }
    const res = await saveNotificationPrefs({
      email_enabled: emailEnabled,
      push_enabled: pushEnabled,
      topics,
      timezone,
      quiet_start: quietStart || null,
      quiet_end: quietEnd || null,
      urgent_override: urgent,
    }).catch(() => ({ ok: false as const, error: "Couldn't save your settings." }));
    setStatus(res.ok ? { error: false, text: "Saved" } : { error: true, text: res.error });
  }

  const field = "rounded-md bg-carbon-800 p-2";
  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <Card>
        <fieldset className="space-y-3">
          <legend className="mb-2 text-sm uppercase tracking-widest text-carbon-500">Channels</legend>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={emailEnabled} disabled={!initial.email_available} onChange={(e) => setEmailEnabled(e.target.checked)} />
            Email notifications
          </label>
          {!initial.email_available ? <p className="text-sm text-carbon-500">Email notifications aren&apos;t available yet.</p> : null}
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={pushEnabled} disabled={!pushAvailable} onChange={(e) => setPushEnabled(e.target.checked)} />
            Push notifications
          </label>
          {pushAvailable ? (
            <Button type="button" variant="secondary" size="sm" onClick={() => void enablePush()}>
              Enable push on this device
            </Button>
          ) : (
            <p className="text-sm text-carbon-500">Push notifications aren&apos;t available yet.</p>
          )}
          {pushStatus ? <p role="status" className="text-sm text-carbon-200">{pushStatus}</p> : null}
        </fieldset>
      </Card>
      <Card>
        <fieldset className="space-y-2">
          <legend className="mb-2 text-sm uppercase tracking-widest text-carbon-500">Topics</legend>
          {TOPICS.map((t) => (
            <label key={t.key} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={topics[t.key] ?? false}
                disabled={t.soon}
                onChange={(e) => setTopics({ ...topics, [t.key]: e.target.checked })}
              />
              {t.label}
              {t.soon ? <span className="text-xs text-carbon-500">Coming soon</span> : null}
            </label>
          ))}
        </fieldset>
      </Card>
      <Card>
        <fieldset className="space-y-3">
          <legend className="mb-2 text-sm uppercase tracking-widest text-carbon-500">Timing</legend>
          <label className="flex flex-col gap-1 text-sm">
            Timezone
            <select value={timezone} onChange={(e) => setTimezone(e.target.value)} className={field}>
              {zones.map((z) => <option key={z} value={z}>{z}</option>)}
            </select>
          </label>
          <div className="flex gap-4">
            <label className="flex flex-col gap-1 text-sm">
              Quiet hours start
              <input type="time" value={quietStart} onChange={(e) => setQuietStart(e.target.value)} className={field} />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              Quiet hours end
              <input type="time" value={quietEnd} onChange={(e) => setQuietEnd(e.target.value)} className={field} />
            </label>
          </div>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={urgent} onChange={(e) => setUrgent(e.target.checked)} />
            Allow urgent fantasy lock reminders during quiet hours
          </label>
        </fieldset>
      </Card>
      <div className="flex items-center gap-3">
        <Button type="submit">Save</Button>
        {status ? (
          <p role={status.error ? "alert" : "status"} className={status.error ? "text-sm text-brand" : "text-sm text-carbon-200"}>
            {status.text}
          </p>
        ) : null}
      </div>
    </form>
  );
}
