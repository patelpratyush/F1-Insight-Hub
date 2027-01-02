"use client";
import Link from "@/components/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

type Item = { href: string; label: string; prefetch?: false };

// Auth-gated pages skip prefetch: a prefetch while signed out caches the sign-in redirect.
const SECTIONS: Item[] = [
  { href: "/", label: "Home" },
  { href: "/calendar", label: "Calendar" },
  { href: "/standings", label: "Standings" },
  { href: "/telemetry", label: "Telemetry" },
  { href: "/replay", label: "Replay" },
  { href: "/predictions", label: "Predictions" },
  { href: "/strategy", label: "Strategy" },
  { href: "/garage", label: "Garage" },
  { href: "/fantasy", label: "Fantasy", prefetch: false },
  { href: "/news", label: "News" },
];
const ACCOUNT: Item[] = [
  { href: "/favorites", label: "Favorites", prefetch: false },
  { href: "/settings/notifications", label: "Settings", prefetch: false },
];

function isCurrent(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

function Wordmark() {
  return (
    <Link href="/" className="display flex items-center gap-2.5 text-2xl">
      <span aria-hidden="true" className="inline-block h-3.5 w-7 -skew-x-[20deg] bg-[repeating-linear-gradient(90deg,var(--color-brand)_0_7px,var(--color-carbon-50)_7px_14px)]" />
      Insight Hub
    </Link>
  );
}

/** Header: wordmark everywhere; section tabs and account links from md up (phones get MobileTabBar). */
export function SiteHeader() {
  const pathname = usePathname();
  return (
    <header className="border-b border-carbon-700 bg-carbon-900">
      <div className="mx-auto flex min-h-14 max-w-7xl items-center gap-x-7 px-5 md:min-h-16 md:flex-wrap md:px-8 md:pt-3 xl:flex-nowrap xl:pt-0">
        <Wordmark />
        <nav aria-label="Main" className="condensed order-last hidden w-full min-w-0 overflow-x-clip whitespace-nowrap text-[17px] font-semibold md:-mx-2.5 md:flex xl:order-none xl:mx-0 xl:w-auto">
          {SECTIONS.map((s) => {
            const current = isCurrent(pathname, s.href);
            return (
              <Link
                key={s.href}
                href={s.href}
                {...(s.prefetch === false ? { prefetch: false } : {})}
                aria-current={current ? "page" : undefined}
                className={`border-b-[3px] px-2.5 pb-2.5 pt-3 xl:pb-[17px] xl:pt-5 hover:bg-carbon-800 ${current ? "border-timing-yellow text-carbon-50" : "border-transparent text-carbon-200"}`}
              >
                {s.label}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto hidden shrink-0 items-center gap-4 text-sm text-carbon-200 md:flex">
          {ACCOUNT.map((a) => (
            <Link key={a.href} href={a.href} {...(a.prefetch === false ? { prefetch: false } : {})} className="hover:text-carbon-50">
              {a.label}
            </Link>
          ))}
          <span className="rounded-md border border-carbon-700 px-2.5 py-1.5 text-xs text-carbon-500">Search ⌘K</span>
        </div>
      </div>
    </header>
  );
}

const ICONS: Record<string, ReactNode> = {
  "/": <path d="M3 11 12 4l9 7v9h-6v-6H9v6H3z" />,
  "/calendar": <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" /></>,
  "/standings": <path d="M4 20V10M10 20V4M16 20v-7M22 20H2" />,
  "/telemetry": <path d="M2 17c4 0 4-10 8-10s4 10 8 10 3-4 4-4" />,
};

function Icon({ children }: { children: ReactNode }) {
  return (
    <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
      {children}
    </svg>
  );
}

/** Phone tab bar: four sections with icons, the rest behind More. */
export function MobileTabBar() {
  const pathname = usePathname();
  const tabs = SECTIONS.slice(0, 4);
  const rest = [...SECTIONS.slice(4), ...ACCOUNT];
  const tab = "flex min-h-11 flex-col items-center justify-center gap-1 text-xs font-semibold";
  return (
    <nav aria-label="Sections" className="fixed inset-x-0 bottom-0 z-10 grid grid-cols-5 border-t border-carbon-700 bg-carbon-900 pb-[env(safe-area-inset-bottom)] md:hidden">
      {tabs.map((s) => {
        const current = isCurrent(pathname, s.href);
        return (
          <Link
            key={s.href}
            href={s.href}
            {...(s.prefetch === false ? { prefetch: false } : {})}
            aria-current={current ? "page" : undefined}
            className={`${tab} py-2 ${current ? "text-timing-yellow" : "text-carbon-200"}`}
          >
            <Icon>{ICONS[s.href]}</Icon>
            {s.label}
          </Link>
        );
      })}
      <details className="group relative">
        <summary className={`${tab} h-full cursor-pointer list-none py-2 text-carbon-200 [&::-webkit-details-marker]:hidden`}>
          <Icon><path d="M4 6h16M4 12h16M4 18h16" /></Icon>
          More
        </summary>
        <div className="absolute bottom-full right-2 mb-2 flex w-48 flex-col rounded-xl border border-carbon-700 bg-carbon-900 py-2 shadow-2xl">
          {rest.map((s) => (
            <Link key={s.href} href={s.href} {...(s.prefetch === false ? { prefetch: false } : {})} className="px-4 py-3 text-sm text-carbon-50 hover:bg-carbon-800">
              {s.label}
            </Link>
          ))}
        </div>
      </details>
    </nav>
  );
}
