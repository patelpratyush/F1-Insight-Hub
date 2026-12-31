import { createAuthClient } from "better-auth/react";
export const authClient = createAuthClient();

/** What to say when signing in or up fails. A server that can't answer isn't the visitor's mistake. */
export const accountError = (error: { status: number; message?: string | undefined }, otherwise: string): string =>
  error.status >= 500 || error.status === 0
    ? "Accounts can't be reached right now. Please try again later."
    : (error.message ?? otherwise);
