import { describe, expect, it } from "vitest";
import { jwtPayload } from "./admin-claim";

const user = { id: "uid-ada", name: "Ada", email: "ada@example.com" };

describe("jwtPayload", () => {
  it("keeps the default user payload and grants nobody when the list is empty", () => {
    expect(jwtPayload(user, undefined)).toEqual(user);
    expect(jwtPayload(user, "")).toEqual(user);
    expect(jwtPayload(user, " , ")).toEqual(user);
  });
  it("adds role=admin only for allowlisted user ids", () => {
    expect(jwtPayload(user, " uid-ops , uid-ada")).toEqual({ ...user, role: "admin" });
    expect(jwtPayload(user, "uid-ops")).toEqual(user);
  });
  it("never grants by email: unverified sign-ups could claim an admin's address", () => {
    expect(jwtPayload(user, "ada@example.com")).toEqual(user);
    expect(jwtPayload({ ...user, id: "attacker" }, "uid-ada,ada@example.com")).toEqual({ ...user, id: "attacker" });
  });
});
