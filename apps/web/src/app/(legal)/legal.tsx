import type { ReactNode } from "react";

// TODO(launch): replace with a real, monitored address before launch (docs/launch-checklist.md).
export const CONTACT_EMAIL = "privacy@your-domain.example";
export const LAST_UPDATED = "2026-12-13";

export function LegalPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <article className="max-w-3xl space-y-4 text-carbon-200 [&_a]:underline text-[17px] leading-relaxed [&_a]:underline-offset-4 [&_h2]:font-display [&_h2]:pt-6 [&_h2]:text-[26px] [&_h2]:font-bold [&_h2]:leading-tight [&_h2]:text-carbon-50 [&_li]:ml-5 [&_ul]:list-disc [&_ul]:space-y-1">
      <h1 className="display text-5xl text-carbon-50 md:text-7xl">{title}</h1>
      <p className="text-[15px] text-carbon-500">Last updated {LAST_UPDATED}</p>
      {children}
    </article>
  );
}
