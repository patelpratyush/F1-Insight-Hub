"use client";
import { useSearchParams } from "next/navigation";

/** Shown after the delete-account action redirects home; client-side so "/" stays static. */
export function AccountDeletedNotice() {
  return useSearchParams().get("account") === "deleted" ? (
    <p role="status" className="rounded-md bg-carbon-800 p-3">Your account has been deleted.</p>
  ) : null;
}
