import type { Metadata } from "next";
import { AccountsGate } from "@/components/auth/accounts-gate";
import { SignUpForm } from "@/components/auth/sign-up-form";

export const metadata: Metadata = { title: "Create account" };

export default function Page() {
  return <AccountsGate title="Create account"><SignUpForm /></AccountsGate>;
}
