import "./globals.css";
import type { Metadata, Viewport } from "next";
import { Saira, Saira_Condensed } from "next/font/google";
import { AppShell } from "@/components/app-shell";
import { env } from "@/lib/env";

const description = "Replay real Formula 1 laps in 3D, compare telemetry, and see predictions and tyre strategies. Unofficial, not affiliated with Formula 1.";

export const metadata: Metadata = {
  metadataBase: new URL(env.BETTER_AUTH_URL),
  title: { default: "F1 Insight Hub", template: "%s · F1 Insight Hub" },
  description,
  // What a shared link shows.
  openGraph: { type: "website", siteName: "F1 Insight Hub", description, images: [{ url: "/images/share.png", width: 1200, height: 630, alt: "F1 Insight Hub: a race car in the garage" }] },
  twitter: { card: "summary_large_image" },
  manifest: "/manifest.webmanifest",
  icons: { apple: "/icons/icon-192.png" },
};

// Self-hosted at build time (no runtime Google request; CSP stays self-only). Static weights, not the
// variable wdth axis: the variable upright+italic pair was ~215 KB preloaded and pushed LCP past budget.
// Body text is never the LCP element: no preload, so the condensed display face gets the bandwidth first.
const saira = Saira({ subsets: ["latin"], weight: ["400", "600", "700"], variable: "--font-saira", preload: false });
// "optional": the LCP heading never waits for or re-renders on a late font (Lighthouse saw 2.3 s of
// render delay with "swap"); cached on later visits, so returning users always get Saira Condensed.
const sairaDisplay = Saira_Condensed({ subsets: ["latin"], weight: "800", variable: "--font-saira-display", display: "optional" });
// Nav, labels and numbers: never the LCP element, so not preloaded.
const sairaCondensed = Saira_Condensed({ subsets: ["latin"], weight: ["600", "700"], variable: "--font-saira-condensed", preload: false });

export const viewport: Viewport = { themeColor: "#1C1E24" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${saira.variable} ${sairaDisplay.variable} ${sairaCondensed.variable}`}>
      <body>
        <AppShell apiBaseUrl={env.API_BASE_URL}>{children}</AppShell>
      </body>
    </html>
  );
}
