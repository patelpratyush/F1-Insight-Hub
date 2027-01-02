import Link from "@/components/link";
import { connection } from "next/server";
import { Suspense, type ReactNode } from "react";
import { accountsUp } from "@/lib/accounts";

const PLACES = [["/garage", "3D garage"], ["/replay", "Lap replays"], ["/predictions", "Predictions"], ["/strategy", "Strategy simulator"], ["/standings", "Standings"]] as const;

/** Instead of a form that can't work. */
export function AccountsOffline() {
  return (
    <div role="status" className="space-y-4">
      <p className="text-[17px] leading-relaxed text-carbon-200">
        Accounts are unavailable right now, so you can&apos;t sign in or create one. Favorites, fantasy teams and notifications need an account and will be back with it.
      </p>
      <p className="text-[17px] leading-relaxed text-carbon-200">Everything else works without one:</p>
      <ul className="flex flex-wrap gap-2">
        {PLACES.map(([href, name]) => (
          <li key={href}><Link href={href} className="inline-flex min-h-11 items-center rounded-lg bg-carbon-800 px-4 font-semibold hover:bg-carbon-700">{name}</Link></li>
        ))}
      </ul>
    </div>
  );
}

async function Gate({ title, children }: { title: string; children: ReactNode }) {
  await connection(); // the answer is for now, not for when the site was built
  return (await accountsUp()) ? children : <Frame title={title}><AccountsOffline /></Frame>;
}

const Frame = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="mx-auto mt-16 flex max-w-md flex-col gap-4">
    <h1 className="display text-5xl">{title}</h1>
    {children}
  </section>
);

/** Shows the form only when accounts can be reached. Checking can take a few seconds while the database wakes. */
export function AccountsGate({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Suspense fallback={<Frame title={title}><p role="status" className="text-carbon-200">Checking that accounts are available&hellip;</p></Frame>}>
      <Gate title={title}>{children}</Gate>
    </Suspense>
  );
}
