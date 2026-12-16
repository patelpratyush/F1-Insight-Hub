import type { Metadata } from "next";
import Link from "next/link";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { NotificationSettings } from "@/components/notification-settings";
import { auth } from "@/lib/auth";
import { getApi } from "@/lib/api";

export const metadata: Metadata = { title: "Notification settings" };

export default async function NotificationSettingsPage() {
  const h = await headers();
  const session = await auth.api.getSession({ headers: h });
  if (!session) redirect("/sign-in?next=/settings/notifications");
  const { token } = await auth.api.getToken({ headers: h });
  const api = getApi(token, h);
  const [prefs, vapid] = await Promise.all([
    api.GET("/v1/notifications/prefs", {}),
    api.GET("/v1/notifications/vapid-key", {}),
  ]);
  if (!prefs.data) throw new Error(`notification prefs: HTTP ${prefs.response.status}`);
  return (
    <section className="space-y-4">
      <h1 className="font-[var(--font-display)] text-4xl font-bold">Notifications</h1>
      <NotificationSettings initial={prefs.data} vapidKey={vapid.data?.public_key ?? null} />
      <Link href="/settings/account" className="text-sm text-carbon-200 underline">Account</Link>
    </section>
  );
}
