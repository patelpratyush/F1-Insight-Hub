import "./globals.css";
import type { Metadata, Viewport } from "next";
import { Saira } from "next/font/google";
import { AppShell } from "@/components/app-shell";
import { env } from "@/lib/env";

export const metadata: Metadata = {
  title: { default: "F1 Insight Hub", template: "%s · F1 Insight Hub" },
  description: "Live F1 data, telemetry, predictions and fantasy. Unofficial, not affiliated with Formula 1.",
  manifest: "/manifest.webmanifest",
  icons: { apple: "/icons/icon-192.png" },
};

// Self-hosted at build time (no runtime request to Google, CSP stays self-only); wdth gives the condensed cut.
const saira = Saira({ subsets: ["latin"], axes: ["wdth"], style: ["normal", "italic"], variable: "--font-saira" });

export const viewport: Viewport = { themeColor: "#1C1E24" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={saira.variable}>
      <body>
        <AppShell apiBaseUrl={env.API_BASE_URL}>{children}</AppShell>
      </body>
    </html>
  );
}
