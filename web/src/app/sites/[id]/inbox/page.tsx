import type { Metadata } from "next";
import { AppBar } from "@/components/studio/AppBar";
import { Inbox } from "@/components/studio/Inbox";
import type { SiteDetail, SubmissionOut } from "@/lib/api";
import { loadOr404, requireMe } from "@/lib/server-api";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Inbox — Pagecraft" };

/** S14: messages sent through the published site's contact form. */
export default async function InboxPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const me = await requireMe(`/sites/${id}/inbox`);
  const site = await loadOr404<SiteDetail>(`/sites/${id}`);
  const messages = await loadOr404<SubmissionOut[]>(`/sites/${id}/submissions`);
  return (
    <>
      <AppBar me={me} crumbs={[{ href: "/sites", label: "Sites" }, { href: `/sites/${id}/edit`, label: site.name }, { label: "Inbox" }]} />
      <Inbox site={site} messages={messages} />
    </>
  );
}
