/** JWT payload: Better Auth's default (the user), plus `role: "admin"` when the user's email is
 * in the ADMIN_EMAILS allowlist (comma-separated, empty by default). The api grants fantasy
 * admin endpoints on that claim only; no auth-schema change is needed. */
export function jwtPayload<U extends { email: string }>(user: U, adminEmails: string | undefined): U & { role?: "admin" } {
  const admins = (adminEmails ?? "").split(",").map((e) => e.trim().toLowerCase()).filter(Boolean);
  return admins.includes(user.email.toLowerCase()) ? { ...user, role: "admin" } : user;
}
