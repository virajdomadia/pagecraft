import type { Metadata } from "next";
import { AppBar } from "@/components/studio/AppBar";
import { UpgradePanel } from "@/components/studio/UpgradePanel";
import type { BillingOut } from "@/lib/api";
import { requireMe, serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Upgrade to Pro · Pagecraft", robots: { index: false } };

/** S13: the Pro plan. Checkout is Razorpay's hosted page; the plan flips when its webhook lands. */
export default async function Upgrade() {
  const me = await requireMe("/upgrade");
  const billing = await serverApi<BillingOut>("/billing");
  return (
    <div className="studio min-h-dvh bg-desk text-ink">
      <AppBar me={me} crumbs={[{ href: "/sites", label: "Sites" }, { label: "Pro" }]} />
      <UpgradePanel initial={billing} demo={me.demo} />
    </div>
  );
}
