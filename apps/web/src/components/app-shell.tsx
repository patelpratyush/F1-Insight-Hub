import Link from "@/components/link";
import type { ReactNode } from "react";
import { CommandPaletteHost } from "./command-palette-host";
import { BrowserSavedBanner } from "./saved-banner";
import { MobileTabBar, SiteHeader } from "./site-nav";

export function SiteFooter() {
  return (
    <footer className="mx-auto flex max-w-7xl flex-wrap gap-x-5 gap-y-2 border-t border-carbon-700 px-6 pb-28 pt-5 text-sm text-carbon-500 md:px-8 md:pb-8">
      <Link href="/privacy" className="hover:underline">Privacy</Link>
      <Link href="/terms" className="hover:underline">Terms</Link>
      <Link href="/about" className="hover:underline">About</Link>
      <Link href="/methodology" className="hover:underline">Methodology</Link>
      <span className="md:ml-auto">Data: Jolpica, OpenF1. Not affiliated with Formula 1.</span>
    </footer>
  );
}

export function AppShell({ apiBaseUrl, children }: { apiBaseUrl: string; children: ReactNode }) {
  return (
    <div>
      <SiteHeader />
      <main className="mx-auto min-h-[calc(100svh-4rem)] max-w-7xl px-5 py-6 md:px-8 md:py-10"><BrowserSavedBanner />{children}</main>
      <SiteFooter />
      <MobileTabBar />
      <CommandPaletteHost apiBaseUrl={apiBaseUrl} />
    </div>
  );
}
