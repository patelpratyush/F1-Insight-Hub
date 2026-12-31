import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AccountSettings } from "@/components/account-settings";
import { currentSession } from "@/lib/accounts";

export const metadata: Metadata = { title: "Account" };

export default async function AccountPage() {
  const session = await currentSession();
  if (!session) redirect("/sign-in?next=/settings/account");
  return (
    <section className="space-y-4">
      <h1 className="font-[var(--font-display)] text-4xl font-bold">Account</h1>
      <AccountSettings />
    </section>
  );
}
