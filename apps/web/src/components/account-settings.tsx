"use client";
import { useState } from "react";
import { Button } from "@f1/ui";
import { deleteAccount } from "@/lib/actions";

export function AccountSettings() {
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onDelete(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const password = String(new FormData(e.currentTarget).get("password") ?? "");
    if (!password) return setError("Enter your password.");
    setError(null);
    setPending(true);
    try {
      // On success the action redirects home, so only failures come back.
      const res = await deleteAccount(password);
      if (!res.ok) setError(res.error);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="space-y-8">
      <section className="space-y-2">
        <h2 className="text-xl font-semibold">Your data</h2>
        <p className="text-carbon-200">A JSON file with everything we store about you.</p>
        <Button asChild variant="secondary">
          <a href="/settings/account/export" download="f1-insight-hub-export.json">Download my data</a>
        </Button>
      </section>
      <form method="post" onSubmit={onDelete} noValidate className="max-w-sm space-y-3">
        <h2 className="text-xl font-semibold">Delete account</h2>
        <p className="text-carbon-200">
          Signs you out everywhere and removes your personal data. Fantasy results stay in leaderboards as
          &ldquo;Former player&rdquo;. This can&apos;t be undone.
        </p>
        <label className="flex flex-col gap-1">
          <span>Confirm with your password</span>
          <input
            name="password"
            type="password"
            required
            autoComplete="current-password"
            className="rounded-md bg-carbon-800 p-3"
          />
        </label>
        {error ? <p role="alert" className="text-brand">{error}</p> : null}
        <Button type="submit" disabled={pending}>Delete my account</Button>
      </form>
    </div>
  );
}
