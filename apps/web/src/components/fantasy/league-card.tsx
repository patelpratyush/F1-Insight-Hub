"use client";

import Link from "@/components/link";
import { useState } from "react";
import type { components } from "@f1/contract";
import { Button, Card } from "@f1/ui";

type LeagueOut = components["schemas"]["LeagueOut"];

export function LeagueCard({ league }: { league: LeagueOut }) {
  return (
    <Link href={`/fantasy/leagues/${league.id}`} className="block">
      <Card className="flex items-center justify-between p-4 hover:bg-carbon-800">
        <span className="font-semibold">{league.name}</span>
        <span className="flex items-center gap-3 text-sm text-carbon-200">
          {league.is_owner ? <span className="rounded bg-carbon-700 px-1.5 text-xs">Owner</span> : null}
          {league.member_count}/{league.max_members} members
        </span>
      </Card>
    </Link>
  );
}

export function LeagueList({ leagues }: { leagues: LeagueOut[] }) {
  if (leagues.length === 0) return <p className="text-carbon-200">You are not in any leagues yet</p>;
  return (
    <ul className="space-y-2">
      {leagues.map((l) => <li key={l.id}><LeagueCard league={l} /></li>)}
    </ul>
  );
}

/** Owner-only: the API returns no code to members, so a removed member never learns a new one. */
export function LeagueInvite({ league, origin }: { league: LeagueOut; origin: string }) {
  const [copied, setCopied] = useState(false);
  if (!league.is_owner || !league.invite_code) return null;
  const share = `${origin}/fantasy/leagues?join=${league.invite_code}`;
  return (
    <Card className="space-y-2 p-4">
      <p className="text-sm text-carbon-200">Invite code</p>
      <div className="flex items-center gap-3">
        <code className="font-mono text-2xl tracking-widest">{league.invite_code}</code>
        <Button type="button" variant="secondary" size="sm" aria-label="Copy invite code"
          onClick={async () => {
            await navigator.clipboard.writeText(league.invite_code ?? "");
            setCopied(true);
          }}>
          {copied ? "Copied" : "Copy"}
        </Button>
      </div>
      <p className="text-xs text-carbon-500">Share link: <span className="break-all">{share}</span></p>
      <p role="status" className="sr-only">{copied ? "Invite code copied" : ""}</p>
    </Card>
  );
}
