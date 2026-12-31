import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Button } from "@f1/ui";
import { oneClickUnsubscribe } from "@/lib/actions";

export const metadata: Metadata = { title: "Unsubscribe", robots: { index: false } };

async function unsubscribe(form: FormData) {
  "use server";
  const token = String(form.get("token") ?? "");
  if (await oneClickUnsubscribe(token)) redirect("/unsubscribe?done=1");
  redirect(`/unsubscribe?failed=1&token=${encodeURIComponent(token)}`);
}

// GET only renders a button: mail scanners prefetch links and must not unsubscribe anyone.
export default async function UnsubscribePage({ searchParams }: { searchParams: Promise<{ token?: string; done?: string; failed?: string }> }) {
  const { token, done, failed } = await searchParams;
  return (
    <section className="mx-auto mt-16 max-w-sm space-y-4">
      <h1 className="font-[var(--font-display)] text-3xl font-bold">Unsubscribe</h1>
      {done ? (
        <p role="status">If the link was valid, you are unsubscribed.</p>
      ) : token ? (
        <form action={unsubscribe} className="space-y-3">
          {failed ? <p role="alert">That didn&apos;t go through, because the service can&apos;t be reached right now. Please try again later.</p> : null}
          <p className="text-carbon-200">Stop receiving these emails?</p>
          <input type="hidden" name="token" value={token} />
          <Button type="submit">Unsubscribe</Button>
        </form>
      ) : (
        <p className="text-carbon-500">This unsubscribe link is incomplete. Use the link from your email.</p>
      )}
    </section>
  );
}
