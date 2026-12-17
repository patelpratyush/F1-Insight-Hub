import type { CSSProperties, ReactNode } from "react";

/**
 * Inline style that themes everything inside to a team colour. Tailwind resolves `--color-team`
 * once at :root, so setting `--team` alone does not reach `bg-team` etc.: set both.
 */
export function teamStyle(color: string): CSSProperties {
  return { "--team": color, "--color-team": color } as CSSProperties;
}

/** Sets the team colour so `bg-team`, `border-team` etc. take it for everything inside. */
export function TeamTheme({ color, children }: { color: string; children: ReactNode }) {
  return <div style={teamStyle(color)}>{children}</div>;
}
