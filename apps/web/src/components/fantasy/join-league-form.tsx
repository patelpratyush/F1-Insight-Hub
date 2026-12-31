"use client";

import { useId, useState } from "react";
import { Button } from "@f1/ui";

export type JoinResult = { ok: true } | { ok: false; status: number; code: string | null };

export const normaliseInviteCode = (raw: string) => raw.trim().toUpperCase().replace(/[\s-]/g, "");

function message(r: Extract<JoinResult, { ok: false }>): string {
  if (r.code === "FULL") return "This league is full";
  if (r.status === 429) return "Too many attempts. Wait a minute and try again.";
  if (r.status >= 500) return "Leagues can't be reached right now. Try again later.";
  return "Invite not found"; // same for unknown and malformed codes
}

/** On success the server action redirects to the league; this form only renders failures. */
export function JoinLeagueForm({ join, initialCode }: { join: (code: string) => Promise<JoinResult>; initialCode: string }) {
  const [code, setCode] = useState(initialCode);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const id = useId();
  return (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        setError("");
        const r = await join(normaliseInviteCode(code));
        setBusy(false);
        if (!r.ok) setError(message(r));
      }}
    >
      <div className="space-y-1">
        <label htmlFor={id} className="block text-sm text-carbon-200">Invite code</label>
        <input id={id} value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" maxLength={20}
          className="rounded-md border border-carbon-700 bg-carbon-950 px-3 py-2 font-mono text-sm uppercase" />
      </div>
      <Button type="submit" variant="secondary" disabled={busy || !code.trim()}>Join league</Button>
      {error ? <p role="alert" className="w-full text-sm text-brand">{error}</p> : null}
    </form>
  );
}
