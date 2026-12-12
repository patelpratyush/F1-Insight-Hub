import { describe, expect, it } from "vitest";
import { jwtPayload } from "./admin-claim";

const user = { id: "u1", name: "Ada", email: "Ada@Example.com" };

describe("jwtPayload", () => {
  it("keeps the default user payload and adds no role by default", () => {
    expect(jwtPayload(user, undefined)).toEqual(user);
    expect(jwtPayload(user, "")).toEqual(user);
  });
  it("adds role=admin for allowlisted emails, case-insensitively", () => {
    expect(jwtPayload(user, " ops@example.com , ada@example.com")).toEqual({ ...user, role: "admin" });
    expect(jwtPayload(user, "ops@example.com")).toEqual(user);
  });
});
