import Link from "next/link";
import type { ReactNode } from "react";
import { CommandPaletteHost } from "./command-palette-host";
import { LeftRail } from "./left-rail";

export function SiteFooter() {
  return (
    <footer className="mx-auto flex max-w-5xl gap-4 px-6 pb-24 text-xs text-carbon-500 md:pb-6">
      <Link href="/privacy" className="hover:underline">Privacy</Link>
      <Link href="/terms" className="hover:underline">Terms</Link>
      <Link href="/about" className="hover:underline">About</Link>
    </footer>
  );
}

export function AppShell({ apiBaseUrl, children }: { apiBaseUrl: string; children: ReactNode }) {
  return (
    <div className="md:pl-48">
      <LeftRail />
      <main className="mx-auto max-w-5xl p-6">{children}</main>
      <SiteFooter />
      <CommandPaletteHost apiBaseUrl={apiBaseUrl} />
    </div>
  );
}
