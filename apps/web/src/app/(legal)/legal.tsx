import type { ReactNode } from "react";

// TODO(launch): replace with a real, monitored address before launch (docs/launch-checklist.md).
export const CONTACT_EMAIL = "privacy@your-domain.example";
export const LAST_UPDATED = "2026-12-13";

export function LegalPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <article className="max-w-3xl space-y-4 text-carbon-200 [&_a]:underline [&_h2]:pt-4 [&_h2]:text-xl [&_h2]:font-bold [&_h2]:text-white [&_li]:ml-5 [&_ul]:list-disc [&_ul]:space-y-1">
      <h1 className="font-[var(--font-display)] text-3xl font-bold text-white">{title}</h1>
      <p className="text-sm text-carbon-500">Last updated {LAST_UPDATED}</p>
      {children}
    </article>
  );
}
