import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const deleteAccount = vi.fn();
vi.mock("@/lib/actions", () => ({ deleteAccount: (...a: unknown[]) => deleteAccount(...a) }));

import { AccountSettings } from "./account-settings";

beforeEach(() => {
  deleteAccount.mockReset();
});

describe("AccountSettings", () => {
  it("links the export download with the export filename", () => {
    render(<AccountSettings />);
    const link = screen.getByRole("link", { name: "Download my data" });
    expect(link).toHaveAttribute("href", "/settings/account/export");
    expect(link).toHaveAttribute("download", "f1-insight-hub-export.json");
  });

  it("requires a password before deleting", async () => {
    render(<AccountSettings />);
    expect(screen.getByLabelText("Confirm with your password")).toBeRequired();
    fireEvent.click(screen.getByRole("button", { name: "Delete my account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter your password.");
    expect(deleteAccount).not.toHaveBeenCalled();
  });

  it("shows the action's error, e.g. a wrong password", async () => {
    deleteAccount.mockResolvedValue({ ok: false, error: "Incorrect password." });
    render(<AccountSettings />);
    fireEvent.change(screen.getByLabelText("Confirm with your password"), { target: { value: "nope-nope-nope" } });
    fireEvent.click(screen.getByRole("button", { name: "Delete my account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect password.");
    expect(deleteAccount).toHaveBeenCalledWith("nope-nope-nope");
    await waitFor(() => expect(screen.getByRole("button", { name: "Delete my account" })).toBeEnabled());
  });
});
