import type { Metadata } from "next";
import Link from "@/components/link";
import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { Card } from "@f1/ui";
import { FavoriteButton } from "@/components/favorite-button";
import { NeedsLiveService } from "@/components/live-only";
import { currentSession } from "@/lib/accounts";
import { auth } from "@/lib/auth";
import { getApi } from "@/lib/api";

export const metadata: Metadata = { title: "Favorites" };

const hrefFor = (kind: string, ref: string) =>
  kind === "race" ? `/races/${ref.replace("-", "/")}` : `/${kind === "driver" ? "drivers" : "teams"}/${ref}`;

export default async function FavoritesPage() {
  const h = await headers();
  const session = await currentSession(h);
  if (!session) redirect("/sign-in?next=/favorites");
  const { token } = await auth.api.getToken({ headers: h });
  const { data } = await getApi(token, h).GET("/v1/favorites", {}).catch(() => ({ data: undefined }));
  const items = data?.items ?? [];
  return (
    <section className="space-y-4">
      <h1 className="font-[var(--font-display)] text-4xl font-bold">Favorites</h1>
      {items.length > 0 ? (
        <Card>
          <ul className="space-y-2">
            {items.map((f) => (
              <li key={`${f.kind}-${f.ref}`} className="flex items-center justify-between gap-4">
                <Link href={hrefFor(f.kind, f.ref)} className="hover:underline">
                  <span className="mr-2 text-xs uppercase tracking-widest text-carbon-500">{f.kind}</span>
                  {f.ref}
                </Link>
                <FavoriteButton kind={f.kind} itemRef={f.ref} label={f.ref} initial signedIn />
              </li>
            ))}
          </ul>
        </Card>
      ) : !data ? (
        <NeedsLiveService what="Your favorites" why="They belong to your account, so there is no saved copy of them." />
      ) : (
        <p className="text-carbon-500">
          No favorites yet. Open a driver or team (search with Ctrl/⌘ K, or start from the{" "}
          <Link href="/standings" className="underline">standings</Link>) and press Favorite.
        </p>
      )}
    </section>
  );
}
