import { savedAt } from "@/lib/api";
import { SavedBanner } from "./saved-banner";

/** Goes inside a page, below its own reads. Says so when any of them came from a saved copy. */
export function SavedNotice() {
  const at = savedAt();
  return at ? <SavedBanner at={at} /> : null;
}
