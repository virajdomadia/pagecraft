import type { Metadata } from "next";
import { VerifyCard } from "@/components/auth/PasswordForms";

export const metadata: Metadata = { title: "Confirm your email · Pagecraft", robots: { index: false } };

export default function Verify() {
  return <VerifyCard />;
}
