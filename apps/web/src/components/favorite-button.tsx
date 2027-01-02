"use client";
import Link from "@/components/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { Button } from "@f1/ui";
import { toggleFavorite } from "@/lib/actions";

type Props = {
  kind: "driver" | "team" | "race";
  /** `ref` is reserved by React, hence `itemRef`. */
  itemRef: string;
  label: string;
  initial: boolean;
  signedIn: boolean;
};

export function FavoriteButton({ kind, itemRef, label, initial, signedIn }: Props) {
  const pathname = usePathname();
  const [on, setOn] = useState(initial);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!signedIn) {
    return (
      <Button asChild variant="secondary" size="sm">
        <Link href={`/sign-in?next=${encodeURIComponent(pathname)}`}>☆ Favorite</Link>
      </Button>
    );
  }

  async function onClick() {
    const next = !on;
    setOn(next);
    setError(null);
    setPending(true);
    try {
      const res = await toggleFavorite(kind, itemRef, next);
      if (!res.ok) throw new Error(res.error);
    } catch {
      setOn(!next);
      setError("Couldn't update favorites. Try again.");
    } finally {
      setPending(false);
    }
  }

  return (
    <span className="inline-flex items-center gap-2">
      <Button variant="secondary" size="sm" aria-pressed={on} aria-label={`Favorite ${label}`} disabled={pending} onClick={onClick}>
        {on ? "★ Favorited" : "☆ Favorite"}
      </Button>
      {error ? <span role="alert" className="text-xs text-brand">{error}</span> : null}
    </span>
  );
}
