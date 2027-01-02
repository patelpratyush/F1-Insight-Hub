import type { Metadata } from "next";
import Link from "@/components/link";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { NotificationSettings } from "@/components/notification-settings";
import { NeedsLiveService } from "@/components/live-only";
import { currentSession } from "@/lib/accounts";
import { auth } from "@/lib/auth";
import { getApi } from "@/lib/api";

export const metadata: Metadata = { title: "Notification settings" };

export default async function NotificationSettingsPage() {
  const h = await headers();
  const session = await currentSession(h);
  if (!session) redirect("/sign-in?next=/settings/notifications");
  const { token } = await auth.api.getToken({ headers: h });
  const api = getApi(token, h);
  const [prefs, vapid] = await Promise.all([
    api.GET("/v1/notifications/prefs", {}).catch(() => null),
    api.GET("/v1/notifications/vapid-key", {}).catch(() => null),
  ]);
  return (
    <section className="space-y-4">
      <h1 className="font-[var(--font-display)] text-4xl font-bold">Notifications</h1>
      {prefs?.data ? (
        <NotificationSettings initial={prefs.data} vapidKey={vapid?.data?.public_key ?? null} />
      ) : (
        <NeedsLiveService what="Your notification settings" why="They belong to your account, so there is no saved copy of them." />
      )}
      <Link href="/settings/account" className="text-sm text-carbon-200 underline">Account</Link>
    </section>
  );
}
