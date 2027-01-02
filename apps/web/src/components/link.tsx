"use client";

import NextLink from "next/link";
import { useState, type ComponentProps } from "react";

/**
 * Next's link, loading the next page ahead when it is pointed at, focused or touched instead of when it comes into
 * view. The home page alone has some fifty links in view, and each one loaded ahead is a request the server works on.
 * `prefetch={false}` never loads ahead: for pages that need an account.
 */
export default function Link({ prefetch, onPointerEnter, onFocus, ...props }: ComponentProps<typeof NextLink>) {
  const [wanted, setWanted] = useState(false);
  return (
    <NextLink
      {...props}
      prefetch={wanted && prefetch !== false ? (prefetch ?? null) : false}
      onPointerEnter={(e) => { setWanted(true); onPointerEnter?.(e); }}
      onFocus={(e) => { setWanted(true); onFocus?.(e); }}
    />
  );
}
