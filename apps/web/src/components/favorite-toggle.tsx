import { headers } from "next/headers";
import { currentSession } from "@/lib/accounts";
import { auth } from "@/lib/auth";
import { getApi } from "@/lib/api";
import { FavoriteButton } from "./favorite-button";

/** Server wrapper: works for anonymous viewers; signed-in viewers get their saved state. */
export async function FavoriteToggle({ kind, itemRef, label }: { kind: "driver" | "team" | "race"; itemRef: string; label: string }) {
  const h = await headers();
  // A star is a small extra: when accounts can't be reached the page must still open.
  const session = await currentSession(h);
  let initial = false;
  if (session) {
    try {
      const { token } = await auth.api.getToken({ headers: h });
      const { data } = await getApi(token, h).GET("/v1/favorites", {});
      initial = data?.items.some((f) => f.kind === kind && f.ref === itemRef) ?? false;
    } catch {
      // unknown, so not marked
    }
  }
  return <FavoriteButton kind={kind} itemRef={itemRef} label={label} initial={initial} signedIn={session !== null} />;
}
