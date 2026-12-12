/** JWT payload: Better Auth's default (the user), plus `role: "admin"` when the user's id is in
 * the ADMIN_USER_IDS allowlist (comma-separated Better Auth user ids, empty by default). Never
 * keyed on email: sign-up does not verify emails, so anyone could register an admin's address.
 * The api grants fantasy admin endpoints on this claim only; no auth-schema change is needed. */
export function jwtPayload<U extends { id: string }>(user: U, adminUserIds: string | undefined): U & { role?: "admin" } {
  const admins = (adminUserIds ?? "").split(",").map((id) => id.trim()).filter(Boolean);
  return admins.includes(user.id) ? { ...user, role: "admin" } : user;
}
