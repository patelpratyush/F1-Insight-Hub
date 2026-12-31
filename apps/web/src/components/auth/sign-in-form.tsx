"use client";
import { useSearchParams, useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@f1/ui";
import { useHydrated } from "@/hooks/use-hydrated";
import { accountError, authClient } from "@/lib/auth-client";
import { safeNext } from "@/lib/safe-next";

export function SignInForm() {
  const params = useSearchParams();
  const router = useRouter();
  const ready = useHydrated();
  const [error, setError] = useState<string | null>(null);
  return (
    // Until the scripts run the browser would submit this itself, and a GET would put the password in the address bar.
    <form
      method="post"
      className="mx-auto mt-16 flex max-w-sm flex-col gap-3"
      onSubmit={async (e) => {
        e.preventDefault();
        const data = new FormData(e.currentTarget);
        const { error } = await authClient.signIn.email({
          email: String(data.get("email")), password: String(data.get("password")),
        }).catch(() => ({ error: { status: 503, message: undefined } }));
        if (error) return setError(accountError(error, "Sign in failed"));
        router.push(safeNext(params.get("next")));
      }}
    >
      <h1 className="display text-5xl">Sign in</h1>
      <label className="flex flex-col gap-1.5 text-sm font-semibold text-carbon-200">
        Email
        <input name="email" type="email" required autoComplete="email" className="rounded-md border border-carbon-700 bg-carbon-800 p-3 text-base font-normal text-carbon-50" />
      </label>
      <label className="flex flex-col gap-1.5 text-sm font-semibold text-carbon-200">
        Password
        <input name="password" type="password" required autoComplete="current-password" className="rounded-md border border-carbon-700 bg-carbon-800 p-3 text-base font-normal text-carbon-50" />
      </label>
      {error ? <p role="alert" className="text-brand">{error}</p> : null}
      <Button type="submit" disabled={!ready}>Sign in</Button>
      <a href="/sign-up" className="text-sm text-carbon-200 underline">Create an account</a>
    </form>
  );
}
