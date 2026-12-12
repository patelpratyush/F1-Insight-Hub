"use client";

import { useId, useState } from "react";
import { Button, Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@f1/ui";

export type CreateResult = { ok: true } | { ok: false; code: string | null; detail: string | null };

/** On success the server action redirects to the new league; failures are shown inline. */
export function CreateLeagueDialog({ create }: { create: (name: string) => Promise<CreateResult> }) {
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const id = useId();
  const valid = name.trim().length >= 3 && name.trim().length <= 40;
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button type="button">Create league</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogTitle className="text-lg font-semibold">Create a league</DialogTitle>
        <DialogDescription className="text-sm text-carbon-200">
          You get an invite code to share. You can own up to 5 leagues.
        </DialogDescription>
        <form
          className="mt-4 space-y-3"
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setError("");
            const r = await create(name.trim());
            setBusy(false);
            if (!r.ok) setError(r.code === "TOO_MANY_LEAGUES" ? "You already own 5 leagues." : r.detail ?? "Could not create the league.");
          }}
        >
          <label htmlFor={id} className="block text-sm text-carbon-200">League name</label>
          <input id={id} value={name} maxLength={40} onChange={(e) => setName(e.target.value)}
            className="w-full rounded-md border border-carbon-700 bg-carbon-950 px-3 py-2 text-sm" />
          <Button type="submit" disabled={busy || !valid}>Create</Button>
          {error ? <p role="alert" className="text-sm text-brand">{error}</p> : null}
        </form>
      </DialogContent>
    </Dialog>
  );
}
