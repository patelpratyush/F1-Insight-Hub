import { savedAt, writtenAt } from "@/lib/api";
import { env } from "@/lib/env";
import { AgeCheck, SavedPageBanner } from "./saved-banner";

/** Goes inside a page, below its own reads. Says so when any of them came from a saved copy. */
export function SavedNotice() {
  const saved = savedAt();
  if (saved) return <SavedPageBanner at={saved} />;
  const written = writtenAt();
  return written ? <AgeCheck at={written} apiBaseUrl={env.API_BASE_URL} /> : null;
}
