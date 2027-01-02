import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { components } from "@f1/contract";

const saveNotificationPrefs = vi.fn();
const savePushSubscription = vi.fn();
const subscribeToPush = vi.fn();
vi.mock("@/lib/actions", () => ({
  saveNotificationPrefs: (...a: unknown[]) => saveNotificationPrefs(...a),
  savePushSubscription: (...a: unknown[]) => savePushSubscription(...a),
}));
vi.mock("@/lib/push", () => ({ subscribeToPush: (...a: unknown[]) => subscribeToPush(...a) }));

import { NotificationSettings } from "./notification-settings";

type Prefs = components["schemas"]["NotificationPrefsOut"];
const prefs = (over: Partial<Prefs> = {}): Prefs => ({
  email_enabled: false,
  push_enabled: false,
  topics: { session_starting: false, race_results: false, favorite_driver_news: false },
  timezone: "Europe/London",
  quiet_start: null,
  quiet_end: null,
  urgent_override: false,
  email_available: true,
  push_available: true,
  ...over,
});

beforeEach(() => {
  saveNotificationPrefs.mockReset().mockResolvedValue({ ok: true });
  savePushSubscription.mockReset().mockResolvedValue({ ok: true });
  subscribeToPush.mockReset();
});

describe("NotificationSettings", () => {
  it("disables email with a message when email is unavailable", () => {
    render(<NotificationSettings initial={prefs({ email_available: false })} vapidKey="key" />);
    expect(screen.getByLabelText("Email notifications")).toBeDisabled();
    expect(screen.getByText("Email notifications aren't available yet.")).toBeInTheDocument();
  });

  it("shows push unavailable and no enable button without a vapid key", () => {
    render(<NotificationSettings initial={prefs({ push_available: false })} vapidKey={null} />);
    expect(screen.getByText("Push notifications aren't available yet.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Enable push on this device" })).toBeNull();
  });

  it("subscribes to push only when the button is clicked", async () => {
    const subscription = { endpoint: "https://fcm.googleapis.com/x", keys: { p256dh: "p", auth: "a" } };
    subscribeToPush.mockResolvedValue({ status: "granted", subscription });
    render(<NotificationSettings initial={prefs()} vapidKey="vapid" />);
    expect(subscribeToPush).not.toHaveBeenCalled();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Enable push on this device" })));
    expect(subscribeToPush).toHaveBeenCalledWith("vapid");
    expect(savePushSubscription).toHaveBeenCalledWith(subscription);
    expect(screen.getByLabelText("Push notifications")).toBeChecked();
  });

  it("explains a denied push permission", async () => {
    subscribeToPush.mockResolvedValue({ status: "denied" });
    render(<NotificationSettings initial={prefs()} vapidKey="vapid" />);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Enable push on this device" })));
    expect(savePushSubscription).not.toHaveBeenCalled();
    expect(screen.getByText(/blocked/)).toBeInTheDocument();
  });

  it("rejects only one quiet-hours bound and does not save", async () => {
    render(<NotificationSettings initial={prefs()} vapidKey={null} />);
    fireEvent.change(screen.getByLabelText("Quiet hours start"), { target: { value: "22:00" } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Save" })));
    expect(screen.getByRole("alert")).toHaveTextContent(/both/);
    expect(saveNotificationPrefs).not.toHaveBeenCalled();
  });

  it("saves quiet hours, topics and shows Saved", async () => {
    render(<NotificationSettings initial={prefs()} vapidKey={null} />);
    fireEvent.change(screen.getByLabelText("Quiet hours start"), { target: { value: "22:00" } });
    fireEvent.change(screen.getByLabelText("Quiet hours end"), { target: { value: "07:00" } });
    fireEvent.click(screen.getByLabelText("Race results"));
    fireEvent.click(screen.getByLabelText("Email notifications"));
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Save" })));
    expect(saveNotificationPrefs).toHaveBeenCalledWith(
      expect.objectContaining({
        email_enabled: true,
        quiet_start: "22:00",
        quiet_end: "07:00",
        timezone: "Europe/London",
        topics: expect.objectContaining({ race_results: true, session_starting: false }),
      }),
    );
    expect(screen.getByText("Saved")).toBeInTheDocument();
  });

  it("offers every topic that the jobs send", () => {
    render(<NotificationSettings initial={prefs()} vapidKey={null} />);
    for (const topic of ["Session starting", "Race results", "News about favorite drivers", "Fantasy lock reminder", "Fantasy scores", "New predictions"]) expect(screen.getByLabelText(topic)).toBeEnabled();
    expect(screen.queryByText("Coming soon")).toBeNull();
  });
});
