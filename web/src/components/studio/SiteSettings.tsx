"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { Avatar } from "@/components/studio/UserMenu";
import { StatusPill } from "@/components/studio/SiteCardView";
import { api, ApiError, errorMessage, toApiError, type DomainStatus, type GithubStatus, type InviteCreated, type InviteOut, type Me, type SiteDetail } from "@/lib/api";
import type { Json } from "@/lib/doc/model";
import { prettyHost } from "@/lib/hosts";
import { tabHeaders } from "@/lib/tab-session";
import { useSlugCheck } from "@/lib/useSlugCheck";

const lbl = "font-mono text-xs font-medium uppercase tracking-[0.08em] text-muted";
const inp =
  "mt-1.5 block w-full rounded-[3px] border border-line bg-paper px-3 py-2 text-[15px] outline-none focus:border-guide focus:ring-2 focus:ring-guide-soft disabled:bg-desk disabled:text-muted";
const primary = "min-h-10 rounded-[3px] bg-guide px-4 text-sm font-bold text-white hover:bg-guide-hover disabled:bg-line disabled:text-ink-2";

function Card({ id, title, children, intro }: { id: string; title: string; intro?: ReactNode; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-20 rounded-[4px] border border-line bg-paper p-5">
      <h2 id={`${id}-h`} className="text-[17px] font-extrabold tracking-tight">
        {title}
      </h2>
      {intro && <p className="mt-1 text-sm text-ink-2">{intro}</p>}
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Notice({ ok, children }: { ok?: boolean; children: ReactNode }) {
  return (
    <p role="status" className={`text-sm ${ok ? "text-mint-ink" : "text-coral-ink"}`}>
      {children}
    </p>
  );
}

/** S10. Owner actions go through `PATCH/DELETE /sites/{id}`; editors see them read-only. */
export function SiteSettings({ initial, me }: { initial: SiteDetail; me: Me }) {
  const router = useRouter();
  const [site, setSite] = useState(initial);
  const owner = site.role === "owner";
  const locked = site.protected;

  return (
    <main id="main" className="mx-auto grid w-full max-w-[1000px] grid-cols-[minmax(0,1fr)] gap-6 px-4 py-8 sm:px-6 md:grid-cols-[200px_minmax(0,1fr)]">
      <nav aria-label="Settings sections" className="md:sticky md:top-20 md:self-start">
        <p className={lbl}>Settings</p>
        <h1 className="mt-1 truncate text-[22px] font-extrabold tracking-tight">{site.name}</h1>
        <ul className="mt-4 grid gap-0.5 text-sm">
          {[
            ["general", "General"],
            ["address", "Address"],
            ...(owner ? [["domain", "Domain"]] : []),
            ["publishing", "Publishing"],
            ["seo", "Search & sharing"],
            ["people", "People"],
            ["export", "Export"],
            ["plan", "Plan"],
            ["danger", "Delete site"],
          ].map(([id, label]) => (
            <li key={id}>
              <a href={`#${id}`} className="block rounded-[3px] px-2 py-1.5 no-underline hover:bg-guide-soft">
                {label}
              </a>
            </li>
          ))}
        </ul>
        <Link href={`/sites/${site.id}/edit`} className="mt-4 inline-flex min-h-10 items-center rounded-[3px] bg-ink px-3 text-sm font-semibold text-white no-underline hover:bg-guide">
          Open the editor
        </Link>
      </nav>

      <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] content-start gap-5">
        {!owner && (
          <p className="rounded-[3px] border border-line bg-guide-soft px-4 py-3 text-sm text-ink-2">
            You&apos;re an <b>editor</b> on this site: you can edit and publish it, but only its owner can rename, move or delete it.
          </p>
        )}
        {locked && owner && (
          <p className="rounded-[3px] border border-line bg-guide-soft px-4 py-3 text-sm text-ink-2">
            Demo sites keep the address they were given and can&apos;t be unpublished or deleted; the whole sandbox is removed after 24 hours.{" "}
            <Link href="/sign-up" className="font-semibold text-guide">
              Create an account
            </Link>{" "}
            to try those.
          </p>
        )}
        <General site={site} owner={owner} onSaved={setSite} />
        <Address site={site} owner={owner && !locked} onSaved={setSite} />
        <Publishing site={site} locked={locked} onChange={setSite} />
        {owner && <Domain site={site} />}
        <Seo site={site} owner={owner} onSaved={setSite} />
        <People site={site} me={me} owner={owner} onChange={setSite} />
        <Export site={site} owner={owner} />
        <Card id="plan" title="Plan">
          <div className="flex flex-wrap items-center justify-between gap-3">
            {me.plan === "pro" ? (
              <p className="text-sm text-ink-2">
                <b className="text-ink">Pro</b>: up to 20 sites, the premium templates and no badge on the published page.
              </p>
            ) : (
              <>
                <p className="text-sm text-ink-2">
                  <b className="text-ink">Free</b>: up to 3 sites, a Pagecraft address and a small “Made with Pagecraft” badge on the published page.
                </p>
                {me.billing ? (
                  <Link href="/upgrade" className="rounded-[3px] border border-guide/60 px-3 py-1.5 text-sm font-semibold text-guide no-underline hover:border-guide">
                    See Pro
                  </Link>
                ) : (
                  <span className="font-mono text-xs text-muted">Pro: coming soon</span>
                )}
              </>
            )}
          </div>
        </Card>
        <Danger site={site} owner={owner && !locked} onDeleted={() => router.push("/sites")} />
      </div>
    </main>
  );
}

function General({ site, owner, onSaved }: { site: SiteDetail; owner: boolean; onSaved: (s: SiteDetail) => void }) {
  const [name, setName] = useState(site.name);
  const [state, setState] = useState<{ busy?: boolean; ok?: string; error?: string }>({});
  async function save(e: FormEvent) {
    e.preventDefault();
    setState({ busy: true });
    try {
      onSaved(await api<SiteDetail>(`/sites/${site.id}`, { method: "PATCH", json: { name: name.trim() } }));
      setState({ ok: "Saved. The editor and dashboard show the new name." });
    } catch (err) {
      setState({ error: errorMessage(err) });
    }
  }
  return (
    <Card id="general" title="General">
      <form onSubmit={save} className="grid gap-3">
        <label className="block">
          <span className={lbl}>Site name</span>
          <input className={inp} value={name} onChange={(e) => setName(e.target.value)} maxLength={60} required disabled={!owner} />
        </label>
        <div className="flex items-center gap-3">
          <button type="submit" className={primary} disabled={!owner || state.busy || !name.trim() || name.trim() === site.name}>
            {state.busy ? "Saving…" : "Save name"}
          </button>
          {state.ok && <Notice ok>{state.ok}</Notice>}
          {state.error && <Notice>{state.error}</Notice>}
        </div>
      </form>
    </Card>
  );
}

function Address({ site, owner, onSaved }: { site: SiteDetail; owner: boolean; onSaved: (s: SiteDetail) => void }) {
  const [slug, setSlug] = useState(site.slug);
  const check = useSlugCheck(slug, { siteId: site.id, current: site.slug });
  const [state, setState] = useState<{ busy?: boolean; ok?: string; error?: string }>({});
  async function save(e: FormEvent) {
    e.preventDefault();
    setState({ busy: true });
    try {
      onSaved(await api<SiteDetail>(`/sites/${site.id}`, { method: "PATCH", json: { slug } }));
      setState({ ok: site.status === "published" ? "Moved. The old address now shows “not published”." : "Saved." });
    } catch (err) {
      if (err instanceof ApiError && typeof err.details.suggestion === "string") setSlug(err.details.suggestion);
      setState({ error: errorMessage(err) });
    }
  }
  return (
    <Card id="address" title="Address" intro={<>Where the site lives: <span className="font-mono text-[13px]">{prettyHost(site.slug)}</span> and <span className="font-mono text-[13px]">/s/{site.slug}</span>.</>}>
      <form onSubmit={save} className="grid gap-3">
        <label className="block">
          <span className={lbl}>Slug</span>
          <input className={`${inp} font-mono text-sm`} value={slug} maxLength={40} disabled={!owner} spellCheck={false} onChange={(e) => setSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, ""))} />
          <span className="mt-1 block min-h-4 text-xs" aria-live="polite">
            {check.state === "bad" ? (
              <span className="text-coral-ink">
                {check.message}
                {check.suggestion && (
                  <>
                    {" "}
                    <button type="button" className="font-semibold text-guide underline" onClick={() => setSlug(check.suggestion!)}>
                      use {check.suggestion}
                    </button>
                  </>
                )}
              </span>
            ) : site.status === "published" && slug !== site.slug ? (
              <span className="text-ink-2">Old links stop working when you move a published site (no redirects).</span>
            ) : null}
          </span>
        </label>
        <div className="flex items-center gap-3">
          <button type="submit" className={primary} disabled={!owner || state.busy || slug === site.slug || check.state !== "ok"}>
            {state.busy ? "Saving…" : "Change address"}
          </button>
          {state.ok && <Notice ok>{state.ok}</Notice>}
          {state.error && <Notice>{state.error}</Notice>}
        </div>
      </form>
    </Card>
  );
}

function Publishing({ site, locked, onChange }: { site: SiteDetail; locked: boolean; onChange: (s: SiteDetail) => void }) {
  const [state, setState] = useState<{ busy?: boolean; error?: string; confirm?: boolean }>({});
  const live = site.status === "published";
  async function unpublish() {
    setState({ busy: true });
    try {
      await api(`/sites/${site.id}/unpublish`, { method: "POST" });
      onChange({ ...site, status: "draft", published_url: null });
      setState({});
    } catch (err) {
      setState({ error: errorMessage(err) });
    }
  }
  return (
    <Card id="publishing" title="Publishing">
      <div className="flex flex-wrap items-center gap-3">
        <StatusPill status={site.status} />
        <p className="text-sm text-ink-2">
          {live ? (
            <>
              Version {site.published_version} is live at{" "}
              <a href={`/s/${site.slug}`} target="_blank" rel="noopener" className="font-mono text-[13px] text-guide">
                /s/{site.slug} ↗
              </a>
            </>
          ) : site.published_version ? (
            "Unpublished. Visitors see “not published”."
          ) : (
            "Not published yet."
          )}
        </p>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Link href={`/sites/${site.id}/edit`} className="inline-flex min-h-10 items-center rounded-[3px] border border-line px-4 text-sm font-semibold no-underline hover:border-ink">
          {live ? "Edit and publish changes" : "Open the editor to publish"}
        </Link>
        {live &&
          !locked &&
          (state.confirm ? (
            <>
              <span className="text-sm text-ink-2">Take it offline?</span>
              <button type="button" className="min-h-10 rounded-[3px] bg-coral px-4 text-sm font-bold text-ink disabled:opacity-60" disabled={state.busy} onClick={unpublish}>
                {state.busy ? "Unpublishing…" : "Yes, unpublish"}
              </button>
              <button type="button" className="min-h-10 px-2 text-sm font-semibold" onClick={() => setState({})}>
                Cancel
              </button>
            </>
          ) : (
            <button type="button" className="min-h-10 rounded-[3px] border border-coral/60 px-4 text-sm font-semibold text-coral-ink hover:bg-coral/10" onClick={() => setState({ confirm: true })}>
              Unpublish
            </button>
          ))}
      </div>
      {state.error && <div className="mt-2"><Notice>{state.error}</Notice></div>}
    </Card>
  );
}

function Seo({ site, owner, onSaved }: { site: SiteDetail; owner: boolean; onSaved: (s: SiteDetail) => void }) {
  const [title, setTitle] = useState(site.seo.title ?? "");
  const [description, setDescription] = useState(site.seo.description ?? "");
  const [state, setState] = useState<{ busy?: boolean; ok?: string; error?: string }>({});
  async function save(e: FormEvent) {
    e.preventDefault();
    setState({ busy: true });
    try {
      const seo = { title: title.trim(), description: description.trim(), og_image: site.seo.og_image ?? "" };
      onSaved(await api<SiteDetail>(`/sites/${site.id}`, { method: "PATCH", json: { seo } as Record<string, Json> }));
      setState({ ok: "Saved. Used the next time you publish." });
    } catch (err) {
      setState({ error: errorMessage(err) });
    }
  }
  return (
    <Card id="seo" title="Search & sharing" intro="The title and description search engines and link previews show. The share image is picked in the publish dialog.">
      <form onSubmit={save} className="grid gap-3">
        <label className="block">
          <span className="flex justify-between">
            <span className={lbl}>Title</span>
            <span className="font-mono text-xs text-muted">{title.length}/70</span>
          </span>
          <input className={inp} value={title} maxLength={70} disabled={!owner} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label className="block">
          <span className="flex justify-between">
            <span className={lbl}>Description</span>
            <span className="font-mono text-xs text-muted">{description.length}/160</span>
          </span>
          <textarea className={`${inp} min-h-[70px]`} value={description} maxLength={160} rows={2} disabled={!owner} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <div className="flex items-center gap-3">
          <button type="submit" className={primary} disabled={!owner || state.busy}>
            {state.busy ? "Saving…" : "Save"}
          </button>
          {state.ok && <Notice ok>{state.ok}</Notice>}
          {state.error && <Notice>{state.error}</Notice>}
        </div>
      </form>
    </Card>
  );
}

function Danger({ site, owner, onDeleted }: { site: SiteDetail; owner: boolean; onDeleted: () => void }) {
  const [typed, setTyped] = useState("");
  const [state, setState] = useState<{ busy?: boolean; error?: string }>({});
  async function remove(e: FormEvent) {
    e.preventDefault();
    setState({ busy: true });
    try {
      await api(`/sites/${site.id}`, { method: "DELETE" });
      onDeleted();
    } catch (err) {
      setState({ error: errorMessage(err) });
    }
  }
  return (
    <section id="danger" aria-labelledby="danger-h" className="scroll-mt-20 rounded-[4px] border border-coral/50 bg-paper p-5">
      <h2 id="danger-h" className="text-[17px] font-extrabold tracking-tight text-coral-ink">
        Delete site
      </h2>
      {site.protected ? (
        <p className="mt-1 text-sm text-ink-2">Demo sites can&apos;t be deleted here. Your copy and anything you published are removed automatically within 24 hours.</p>
      ) : (
      <>
      <p className="mt-1 text-sm text-ink-2">
        Deletes the document, every published version and uploaded image. The address stops working at once. This can&apos;t be undone.
      </p>
      <form onSubmit={remove} className="mt-4 grid gap-3">
        <label className="block">
          <span className={lbl}>Type the site&apos;s name to confirm: {site.name}</span>
          <input className={inp} value={typed} disabled={!owner} onChange={(e) => setTyped(e.target.value)} autoComplete="off" />
        </label>
        <div className="flex items-center gap-3">
          <button type="submit" disabled={!owner || state.busy || typed.trim() !== site.name} className="min-h-10 rounded-[3px] bg-coral px-4 text-sm font-bold text-ink disabled:opacity-40">
            {state.busy ? "Deleting…" : "Delete this site"}
          </button>
          {state.error && <Notice>{state.error}</Notice>}
        </div>
      </form>
      </>
      )}
    </section>
  );
}

/**
 * L4: members, pending invites and the invite form. With email off (or in the demo, where only
 * @example.com addresses can be invited) the owner gets the link to share instead; only an
 * account with the invited address can accept it.
 */
function People({ site, me, owner, onChange }: { site: SiteDetail; me: Me; owner: boolean; onChange: (s: SiteDetail) => void }) {
  const [pending, setPending] = useState<InviteOut[]>([]);
  const [address, setAddress] = useState("");
  const [state, setState] = useState<{ busy?: boolean; error?: string; sent?: InviteCreated }>({});
  const [copied, setCopied] = useState(false);
  const [confirm, setConfirm] = useState<string | null>(null);
  const [listError, setListError] = useState<string | null>(null); // keeps a shown invite link

  useEffect(() => {
    if (owner) api<InviteOut[]>(`/sites/${site.id}/invites`).then(setPending, () => {});
  }, [owner, site.id]);

  async function invite(e: FormEvent) {
    e.preventDefault();
    setState({ busy: true });
    setCopied(false);
    try {
      const sent = await api<InviteCreated>(`/sites/${site.id}/invites`, { method: "POST", json: { email: address } });
      setPending((p) => [...p.filter((i) => i.email !== sent.invite.email), sent.invite]);
      setAddress("");
      setState({ sent });
    } catch (err) {
      setState({ error: errorMessage(err) });
    }
  }

  async function revoke(id: string) {
    try {
      await api(`/sites/${site.id}/invites/${id}`, { method: "DELETE" });
      setPending((p) => p.filter((i) => i.id !== id));
      setListError(null);
    } catch (err) {
      setListError(errorMessage(err));
    }
  }

  async function remove(id: string) {
    try {
      await api(`/sites/${site.id}/members/${id}`, { method: "DELETE" });
      onChange({ ...site, members: site.members.filter((m) => m.id !== id) });
      setConfirm(null);
      setListError(null);
    } catch (err) {
      setListError(errorMessage(err));
    }
  }

  const row = "flex min-w-0 items-center gap-3 rounded-[3px] border border-line px-3 py-2";
  const small = "min-h-8 shrink-0 rounded-[3px] border border-line px-2.5 text-xs font-semibold text-ink-2 hover:border-guide";
  return (
    <Card id="people" title="People" intro="Who can open this site in the editor and edit it with you, live.">
      <ul className="grid grid-cols-[minmax(0,1fr)] gap-2" aria-label="Members">
        {site.members.map((m) => (
          <li key={m.id} className={row}>
            <Avatar name={m.name} colour={m.avatar_colour} size={28} />
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold">
                {m.name} {m.id === me.id && <span className="font-normal text-muted">(you)</span>}
              </span>
              <span className="block truncate font-mono text-xs text-muted">{m.email}</span>
            </span>
            <span className="rounded-full bg-desk px-2 py-0.5 font-mono text-xs capitalize">{m.role}</span>
            {owner &&
              m.role !== "owner" &&
              (confirm === m.id ? (
                <span className="flex gap-1.5">
                  <button type="button" className={small} onClick={() => setConfirm(null)} autoFocus>
                    Keep
                  </button>
                  <button type="button" className="min-h-8 rounded-[3px] bg-coral px-2.5 text-xs font-bold text-ink" onClick={() => remove(m.id)}>
                    Remove {m.name.split(" ")[0]}
                  </button>
                </span>
              ) : (
                <button type="button" className={small} onClick={() => setConfirm(m.id)} aria-label={`Remove ${m.name}`}>
                  Remove
                </button>
              ))}
          </li>
        ))}
      </ul>
      {listError && (
        <div className="mt-2">
          <Notice>{listError}</Notice>
        </div>
      )}

      {owner && (
        <>
          {pending.length > 0 && (
            <>
              <h3 className={`${lbl} mt-5`}>Invited, not joined yet</h3>
              <ul className="mt-2 grid gap-2" aria-label="Pending invites">
                {pending.map((i) => (
                  <li key={i.id} className={row}>
                    <span className="min-w-0 flex-1 truncate font-mono text-sm">{i.email}</span>
                    <span className="hidden text-xs text-muted sm:inline">
                      until {new Date(i.expires_at).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}
                    </span>
                    <button type="button" className={small} onClick={() => revoke(i.id)} aria-label={`Cancel the invite to ${i.email}`}>
                      Cancel invite
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
          <form onSubmit={invite} className="mt-5 grid gap-2 sm:grid-cols-[1fr_auto] sm:items-end">
            <label className="block">
              <span className={lbl}>Invite an editor by email</span>
              <input
                className={inp}
                type="email"
                required
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                placeholder={site.protected ? "someone@example.com" : "name@company.in"}
                autoComplete="off"
              />
            </label>
            <button type="submit" className={primary} disabled={state.busy || !address.trim()}>
              {state.busy ? "Inviting…" : "Send invite"}
            </button>
          </form>
          {site.protected && <p className="mt-2 text-xs text-muted">In the demo you can invite @example.com addresses only. The link appears here instead of going by email.</p>}
          {state.error && (
            <div className="mt-2">
              <Notice>{state.error}</Notice>
            </div>
          )}
          {state.sent?.emailed && (
            <div className="mt-2">
              <Notice ok>Invite emailed to {state.sent.invite.email}. It works for 7 days.</Notice>
            </div>
          )}
          {state.sent?.link && (
            <div className="mt-3 rounded-[3px] border border-line bg-guide-soft p-3" role="status">
              <p className="text-sm text-ink-2">
                {site.protected ? (
                  <>
                    <b className="text-ink">Email is off in the demo.</b> Here&apos;s the link that {state.sent.invite.email} would get. In the demo it opens a
                    preview of the invite only: demo invites can&apos;t be accepted.
                  </>
                ) : (
                  <>
                    <b className="text-ink">This invite wasn&apos;t emailed.</b> Send the link to {state.sent.invite.email} yourself. Anyone who signs up with
                    that address can accept it, for 7 days, so share it with them only.
                  </>
                )}
              </p>
              <div className="mt-2 flex gap-2">
                <input className={`${inp} !mt-0 font-mono text-xs`} readOnly value={state.sent.link} aria-label="Invite link" onFocus={(e) => e.currentTarget.select()} />
                <button type="button" className={small} onClick={() => navigator.clipboard?.writeText(state.sent?.link ?? "").then(() => setCopied(true), () => {})}>
                  {copied ? "Copied" : "Copy"}
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </Card>
  );
}

/** Save a file the API sends (fetch, so a teammate tab's session header goes with it). */
async function download(path: string, name: string): Promise<Response> {
  const res = await fetch(`/api${path}`, { credentials: "same-origin", headers: tabHeaders() });
  if (!res.ok) throw await toApiError(res);
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return res;
}

/**
 * S17 (D3): Download = the published page as static files that open from disk, plus
 * pagecraft.json for Import. GitHub (owner only) appears once the OAuth app is configured.
 */
function Export({ site, owner }: { site: SiteDetail; owner: boolean }) {
  const [state, setState] = useState<{ busy?: boolean; error?: string; linked?: number }>({});
  async function zip() {
    setState({ busy: true });
    try {
      const res = await download(`/sites/${site.id}/export.zip`, `${site.slug}.zip`);
      setState({ linked: Number(res.headers.get("x-pagecraft-linked-images")) || 0 });
    } catch (err) {
      setState({ error: errorMessage(err) });
    }
  }
  return (
    <Card
      id="export"
      title="Export"
      intro={
        <>
          Take your site with you: plain HTML, CSS and images that open from disk, plus <span className="font-mono text-[13px]">pagecraft.json</span> to import it back.{" "}
          {site.published_version ? `The zip holds published version ${site.published_version}.` : "Not published yet, so the zip holds the current draft."}
        </>
      }
    >
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className={primary} onClick={zip} disabled={state.busy}>
          {state.busy ? "Building the zip…" : "Download zip"}
        </button>
        {state.error && <Notice>{state.error}</Notice>}
      </div>
      {state.linked ? (
        <p className="mt-2 text-sm text-ink-2" role="status">
          {state.linked} {state.linked === 1 ? "photo" : "photos"} didn&apos;t fit in one download, so the page links to {state.linked === 1 ? "it" : "them"} on Pagecraft. The zip still imports back; the README says how to keep them for good.
        </p>
      ) : null}
      {owner && <Github site={site} />}
    </Card>
  );
}

function Github({ site }: { site: SiteDetail }) {
  const [gh, setGh] = useState<GithubStatus | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [repo, setRepo] = useState("");
  const [onPublish, setOnPublish] = useState(true);
  const [back, setBack] = useState<string | null>(null);
  const [state, setState] = useState<{ busy?: string; ok?: string; error?: string; replace?: string }>({});

  useEffect(() => {
    setBack(new URLSearchParams(window.location.search).get("github"));
    api<GithubStatus>(`/sites/${site.id}/github`).then(
      (s) => {
        setGh(s);
        setRepo(s.repo ?? s.suggestion ?? "");
        setOnPublish(s.repo ? s.push_on_publish : true);
      },
      () => setLoadError(true),
    );
  }, [site.id]);

  async function run(label: string, fn: () => Promise<GithubStatus>, ok: (s: GithubStatus) => string) {
    setState({ busy: label });
    try {
      const s = await fn();
      setGh(s);
      setState({ ok: ok(s) });
    } catch (err) {
      setState(err instanceof ApiError && err.code === "repo_not_empty" ? { replace: err.message } : { error: errorMessage(err) });
    }
  }

  function save(replace: boolean) {
    run(
      "save",
      () => api<GithubStatus>(`/sites/${site.id}/github`, { method: "POST", json: { repo, push_on_publish: onPublish, replace } }),
      (s) => `Saved. ${s.push_on_publish ? "Every publish now pushes to" : "Push now sends the site to"} ${s.repo}.`,
    );
  }

  const box = "mt-5 border-t border-line pt-4";
  if (loadError)
    return (
      <div className={box}>
        <Notice>GitHub status didn&apos;t load. Reload the page to try again.</Notice>
      </div>
    );
  if (!gh)
    return (
      <div className={box}>
        <p className="text-sm text-muted" aria-busy="true">
          Checking GitHub…
        </p>
      </div>
    );
  if (!gh.available)
    return (
      <div className={box}>
        <h3 className={lbl}>Push to GitHub</h3>
        <p className="mt-1.5 text-sm text-ink-2">GitHub push isn&apos;t switched on for this Pagecraft yet. The zip above holds the same files.</p>
      </div>
    );
  if (!gh.login)
    return (
      <div className={box}>
        <h3 className={lbl}>Push to GitHub</h3>
        <p className="mt-1.5 text-sm text-ink-2">Commit the same files to a repo in your GitHub account, again on every publish, so the site has a history outside Pagecraft.</p>
        {back === "error" && (
          <div className="mt-2">
            <Notice>GitHub didn&apos;t connect. Try again.</Notice>
          </div>
        )}
        <a
          href={`/api/auth/github?site_id=${site.id}`}
          className="mt-3 inline-flex min-h-10 items-center rounded-[3px] bg-ink px-4 text-sm font-semibold text-white no-underline hover:bg-guide"
        >
          Connect GitHub
        </a>
      </div>
    );

  const choices = Array.from(new Set([gh.suggestion, gh.repo, ...gh.repos].filter((r): r is string => Boolean(r))));
  const saved = gh.repo === repo && gh.push_on_publish === onPublish;
  return (
    <div className={box}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className={lbl}>Push to GitHub</h3>
        <span className="text-sm text-ink-2">
          Connected as <b className="font-mono text-[13px] text-ink">{gh.login}</b>
          <button
            type="button"
            className="ml-2 text-sm font-semibold text-guide underline"
            onClick={() =>
              run(
                "disconnect",
                async () => {
                  await api(`/auth/github`, { method: "DELETE" });
                  return { ...gh, login: null, push_on_publish: false, repos: [], suggestion: null };
                },
                () => "Disconnected. Pagecraft's access is revoked on GitHub too.",
              )
            }
          >
            Disconnect
          </button>
        </span>
      </div>
      <form
        className="mt-3 grid gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          save(false);
        }}
      >
        <label className="block">
          <span className={lbl}>Repository</span>
          <select
            className={`${inp} font-mono text-sm`}
            value={repo}
            onChange={(e) => {
              setRepo(e.target.value);
              setState({});
            }}
          >
            {choices.map((r) => (
              <option key={r} value={r}>
                {r === gh.suggestion && !gh.repos.includes(r) && r !== gh.repo ? `${r} (new repo)` : r}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" className="size-4 accent-[#4338ca]" checked={onPublish} onChange={(e) => setOnPublish(e.target.checked)} />
          Push on every publish
        </label>
        <div className="flex flex-wrap items-center gap-2">
          <button type="submit" className={primary} disabled={Boolean(state.busy) || !repo || saved}>
            {state.busy === "save" ? "Saving…" : "Save"}
          </button>
          <button
            type="button"
            className="min-h-10 rounded-[3px] border border-line px-4 text-sm font-semibold hover:border-ink disabled:opacity-50"
            disabled={Boolean(state.busy) || !gh.repo}
            onClick={() => run("push", () => api<GithubStatus>(`/sites/${site.id}/github/push`, { method: "POST" }), (s) => (s.last?.ok ? "Pushed." : ""))}
          >
            {state.busy === "push" ? "Pushing…" : "Push now"}
          </button>
          {state.ok && <Notice ok>{state.ok}</Notice>}
          {state.error && <Notice>{state.error}</Notice>}
        </div>
        {state.replace && (
          <div role="alert" className="grid gap-2 rounded-[3px] border border-coral/50 bg-coral/10 px-3 py-2.5 text-sm">
            <p>
              <b>{repo} already has other files.</b> {state.replace}
            </p>
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={() => save(true)} className="min-h-10 rounded-[3px] bg-coral-ink px-4 text-sm font-bold text-white">
                Replace its files
              </button>
              <button type="button" onClick={() => setState({})} className="min-h-10 rounded-[3px] border border-line bg-paper px-4 text-sm font-semibold hover:border-ink">
                Pick another repo
              </button>
            </div>
          </div>
        )}
      </form>
      {gh.last && (
        <p className={`mt-3 text-sm ${gh.last.ok ? "text-ink-2" : "text-coral-ink"}`} role="status">
          <span className="font-mono text-xs text-muted">
            Last push, {new Date(gh.last.at).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}:
          </span>{" "}
          {gh.last.message}
          {gh.last.url && (
            <>
              {" "}
              <a href={gh.last.url} target="_blank" rel="noopener noreferrer" className="font-semibold text-guide">
                See the commit ↗
              </a>
            </>
          )}
        </p>
      )}
    </div>
  );
}

const POLL_MS = 8000;
const POLL_TRIES = 45; // about six minutes of "checking…", then a button

/** Strip what people paste from the address bar: "https://www.kaapi.in/menu" → "www.kaapi.in". */
function hostOnly(raw: string): string {
  return raw.trim().replace(/^[a-z]+:\/\//i, "").split(/[/?#]/)[0];
}

/**
 * S16 (D1): attach the site's own domain. Owner only. Vercel verifies it and checks DNS; this
 * polls `GET /sites/{id}/domain` while it's pending, so pending → live shows without a reload.
 */
function Domain({ site }: { site: SiteDetail }) {
  const [d, setD] = useState<DomainStatus | null>(null);
  const [loadError, setLoadError] = useState(false);
  const [value, setValue] = useState("");
  const [state, setState] = useState<{ busy?: string; error?: string; removed?: string }>({});
  const [tries, setTries] = useState(0);
  const [confirm, setConfirm] = useState(false);

  useEffect(() => {
    api<DomainStatus>(`/sites/${site.id}/domain`).then(setD, () => setLoadError(true));
  }, [site.id]);

  const pending = d?.status === "pending";
  useEffect(() => {
    if (!pending || tries >= POLL_TRIES) return;
    const t = setTimeout(() => {
      api<DomainStatus>(`/sites/${site.id}/domain`).then(
        (s) => {
          setD(s);
          setTries((n) => n + 1);
        },
        () => setTries((n) => n + 1),
      );
    }, POLL_MS);
    return () => clearTimeout(t);
  }, [pending, tries, site.id]);

  async function add(e: FormEvent) {
    e.preventDefault();
    setState({ busy: "add" });
    try {
      setD(await api<DomainStatus>(`/sites/${site.id}/domain`, { method: "POST", json: { domain: hostOnly(value) } }));
      setTries(0);
      setState({});
    } catch (err) {
      setState({ error: errorMessage(err) });
    }
  }

  async function remove() {
    setState({ busy: "remove" });
    try {
      await api(`/sites/${site.id}/domain`, { method: "DELETE" });
      setD((cur) => (cur ? { ...cur, domain: null, status: "none", records: [], problem: null, redirect: null } : cur));
      setConfirm(false);
      setState({ removed: d?.domain ?? undefined });
    } catch (err) {
      setState({ error: errorMessage(err) });
    }
  }

  const intro = (
    <>
      Serve this site at an address you own, like <span className="font-mono text-[13px]">kaapicorner.in</span>, with HTTPS. The Pagecraft address keeps working.
    </>
  );
  if (loadError)
    return (
      <Card id="domain" title="Domain" intro={intro}>
        <Notice>The domain status didn&apos;t load. Reload the page to try again.</Notice>
      </Card>
    );
  if (!d)
    return (
      <Card id="domain" title="Domain" intro={intro}>
        <div aria-busy="true" aria-label="Loading the domain" className="h-10 w-full max-w-md animate-pulse rounded-[3px] bg-desk motion-reduce:animate-none" />
      </Card>
    );
  if (!d.available)
    return (
      <Card id="domain" title="Domain">
        <p className="text-sm text-muted">Custom domains aren&apos;t switched on for this Pagecraft yet.</p>
      </Card>
    );
  if (!d.domain)
    return (
      <Card id="domain" title="Domain" intro={intro}>
        {d.allowed ? (
          <form onSubmit={add} className="grid max-w-md gap-2">
            <label className="block">
              <span className={lbl}>Your domain</span>
              <input
                className={`${inp} font-mono text-sm`}
                value={value}
                onChange={(e) => setValue(e.target.value)}
                placeholder="kaapicorner.in"
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                inputMode="url"
                maxLength={260}
                aria-describedby="domain-help"
                required
              />
            </label>
            <p id="domain-help" className="text-xs text-muted">
              A domain you&apos;ve bought (www is redirected to it) or a subdomain like menu.kaapicorner.in.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <button type="submit" className={primary} disabled={Boolean(state.busy) || !value.trim()}>
                {state.busy === "add" ? "Adding…" : "Add domain"}
              </button>
              {state.error && <Notice>{state.error}</Notice>}
            </div>
            {state.removed && (
              <p role="status" className="text-sm text-ink-2">
                {state.removed} is removed. Now delete its DNS records (A, CNAME and the _pagecraft TXT) where you bought it.
              </p>
            )}
          </form>
        ) : (
          <p className="text-sm text-ink-2">
            Demo sandboxes can&apos;t attach a domain.{" "}
            <Link href="/sign-up" className="font-semibold text-guide">
              Create an account
            </Link>{" "}
            to try it.
          </p>
        )}
      </Card>
    );

  const live = d.status === "live";
  return (
    <Card id="domain" title="Domain" intro={intro}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="min-w-0 break-all font-mono text-[15px] font-semibold">
          {live ? (
            <a href={`https://${d.domain}`} target="_blank" rel="noopener noreferrer" className="text-ink">
              {d.domain} ↗
            </a>
          ) : (
            d.domain
          )}
        </p>
        <span role="status" className={`rounded-full px-2.5 py-0.5 font-mono text-xs font-semibold ${live ? "bg-mint/15 text-mint-ink" : "bg-guide-soft text-guide"}`}>
          {live ? (site.published_version ? "Live" : "Connected") : tries >= POLL_TRIES ? "Not connected yet" : d.problem ? "Waiting for DNS" : "Checking…"}
        </span>
      </div>
      {live && site.published_version > 0 && (
        <p className="mt-2 text-sm text-ink-2">
          Your site is live here with HTTPS{d.redirect ? `, and ${d.redirect} redirects to it` : ""}. Search engines and link previews now use this address.
        </p>
      )}
      {live && !site.published_version && <p className="mt-2 text-sm text-ink-2">Connected. Publish the site and it will appear here.</p>}
      {d.problem && (
        <p className={`mt-2 text-sm ${live ? "text-muted" : "text-ink-2"}`} aria-live="polite">
          {d.problem}.
        </p>
      )}
      {!live && d.records.length > 0 && <DnsRecords records={d.records} />}
      {!live && tries >= POLL_TRIES && (
        <button type="button" className="mt-3 text-sm font-semibold text-guide underline" onClick={() => setTries(0)}>
          Check again
        </button>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
        {confirm ? (
          <>
            <span className="text-sm text-ink-2">
              Stop serving the site at {d.domain}? Then delete its DNS records where you bought it, so nobody else can point it at their page.
            </span>
            <button type="button" onClick={remove} disabled={state.busy === "remove"} className="min-h-10 rounded-[3px] bg-coral-ink px-4 text-sm font-bold text-white disabled:opacity-60">
              {state.busy === "remove" ? "Removing…" : "Remove"}
            </button>
            <button type="button" onClick={() => setConfirm(false)} className="min-h-10 rounded-[3px] border border-line px-4 text-sm font-semibold hover:border-ink">
              Keep it
            </button>
          </>
        ) : (
          <button type="button" onClick={() => setConfirm(true)} className="min-h-10 rounded-[3px] border border-line px-4 text-sm font-semibold hover:border-ink">
            Remove domain
          </button>
        )}
        {state.error && <Notice>{state.error}</Notice>}
      </div>
    </Card>
  );
}

/** The records to add where the domain was bought, each value one click to copy. */
function DnsRecords({ records }: { records: DomainStatus["records"] }) {
  const [copied, setCopied] = useState<string | null>(null);
  useEffect(() => {
    if (!copied) return;
    const t = setTimeout(() => setCopied(null), 2000);
    return () => clearTimeout(t);
  }, [copied]);
  const row = "sm:grid-cols-[64px_96px_minmax(0,1fr)_auto]";
  return (
    <div className="mt-3 rounded-[3px] border border-line">
      <div className={`hidden gap-3 bg-desk px-3 py-2 sm:grid ${row}`}>
        <span className={lbl}>Type</span>
        <span className={lbl}>Name</span>
        <span className={lbl}>Value</span>
        <span className="sr-only">Copy</span>
      </div>
      <ul>
        {records.map((r) => (
          <li key={`${r.type}-${r.name}`} className={`grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 border-t border-line px-3 py-2.5 first:border-t-0 sm:first:border-t ${row}`}>
            <span className="font-mono text-sm font-semibold">
              {r.type}
              <span className="font-normal text-ink-2 sm:hidden"> · {r.name}</span>
            </span>
            <span className="hidden break-all font-mono text-sm sm:block">{r.name}</span>
            <span className="col-span-2 row-start-2 break-all font-mono text-sm text-ink-2 sm:col-span-1 sm:col-start-3 sm:row-start-1">{r.value}</span>
            <button
              type="button"
              className="col-start-2 row-start-1 rounded-[3px] border border-line px-2.5 py-1 text-xs font-semibold hover:border-ink sm:col-start-4"
              onClick={() => navigator.clipboard?.writeText(r.value).then(() => setCopied(r.type + r.name + r.value), () => {})}
              aria-label={`Copy the ${r.type} record's value`}
            >
              {copied === r.type + r.name + r.value ? "Copied" : "Copy"}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
