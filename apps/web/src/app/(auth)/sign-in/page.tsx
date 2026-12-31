import type { Metadata } from "next";
import { AccountsGate } from "@/components/auth/accounts-gate";
import { SignInForm } from "@/components/auth/sign-in-form";

export const metadata: Metadata = { title: "Sign in" };

export default function Page() {
  return <AccountsGate title="Sign in"><SignInForm /></AccountsGate>;
}
