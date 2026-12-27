"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Canvas, type Width } from "@/components/editor/Canvas";
import { Inspector } from "@/components/editor/Inspector";
import { History, type SnapshotContent } from "@/components/editor/History";
import { Layers } from "@/components/editor/Layers";
import { PresenceList, usePeers } from "@/components/editor/Peers";
import { Library } from "@/components/editor/Library";
import { PublishDialog } from "@/components/editor/PublishDialog";
import { ThemePanel } from "@/components/editor/ThemePanel";
import { TopBar } from "@/components/editor/TopBar";
import { SiteRenderer } from "@/components/renderer/SiteRenderer";
import { api, ApiError, errorMessage, type Me, type SiteDetail, type TeammateOut } from "@/lib/api";
import { roots, type SiteContent } from "@/lib/doc/model";
import { deleteSection, duplicateSection, insertSection, moveSection, replaceContent, sectionIndex, setSeo, setTheme, type ThemeKey } from "@/lib/doc/ops";
import { useSiteDoc } from "@/lib/doc/useSiteDoc";
import { useComments } from "@/lib/comments";
import { Comments } from "@/components/editor/Comments";
import { MAX_SECTIONS, newSection, REGISTRY } from "@/sections/registry";
import type { SectionType } from "@/sections/types";
import "./editor.css";

type Toast = { message: string; action?: { label: string; run: () => void }; tone?: "error" };

function useWide(): boolean | null {
  const [wide, setWide] = useState<boolean | null>(null);
  useEffect(() => {
    const mq = window.matchMedia("(min-width: 1024px)");
    const update = () => setWide(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);
  return wide;
}

function isTyping(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  return !!el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));
}

/** S5: the editor — layers · canvas · inspector over one Y.Doc. */
export function Editor({ site, me, fresh, together = false }: { site: SiteDetail; me: Me; fresh: boolean; together?: boolean }) {
  const sd = useSiteDoc(site.id, me.id);
  const notes = useComments(site.id, sd.commentsRev);
  const { content, doc, change } = sd;
  const wide = useWide();
  const [selected, setSelected] = useState<string | null>(null);
  const [tab, setTab] = useState<"content" | "design">("content");
  const [thread, setThread] = useState<{ id: string; n: number } | null>(null); // pin → thread
  const [width, setWidth] = useState<Width>("desktop");
  const [panel, setPanel] = useState<"layers" | "library" | "history">("layers");
  const [preview, setPreview] = useState<SnapshotContent | null>(null);
  const [restoring, setRestoring] = useState(false);
  const [drawIn, setDrawIn] = useState<string | null>(null);
  const [publishing, setPublishing] = useState(false);
  const [published, setPublished] = useState(site.status === "published");
  const [slug, setSlug] = useState(site.slug);
  const [toast, setToast] = useState<Toast | null>(null);
  // L3: in a demo sandbox, the other demo user can be opened in a second tab.
  const teammate = me.demo ? site.members.find((m) => m.id !== me.id) : undefined;
  const [invite, setInvite] = useState(together && !!teammate);

  async function openTeammate() {
    const win = window.open("", "_blank"); // opened inside the click, so no popup blocker
    try {
      const { token } = await api<TeammateOut>("/auth/demo/teammate", { method: "POST" });
      if (!win) throw new Error("blocked");
      win.opener = null;
      win.location.href = `/sites/${site.id}/edit#teammate=${token}`;
      setInvite(false);
    } catch (err) {
      win?.close();
      setToast({ message: err instanceof Error && err.message === "blocked" ? "Your browser blocked the new tab. Allow pop-ups for this site and try again." : errorMessage(err), tone: "error" });
    }
  }
  // Edited since the last publish: the server's timestamps (5 s of clock-skew slack), then any save in this session.
  const [dirty, setDirty] = useState(
    !!site.published_at && new Date(site.updated_at).getTime() > new Date(site.published_at).getTime() + 5000,
  );
  useEffect(() => {
    if (sd.save === "saving") setDirty(true);
  }, [sd.save]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), toast.action ? 6000 : 3500);
    return () => clearTimeout(t);
  }, [toast]);

  useEffect(() => {
    if (fresh && sd.status === "ready") {
      setToast({ message: "Your site is ready. Click any text on the page to edit it." });
      window.history.replaceState(null, "", `/sites/${site.id}/edit`);
    }
  }, [fresh, sd.status, site.id]);
  useEffect(() => {
    if (together) window.history.replaceState(null, "", `/sites/${site.id}/edit`);
  }, [together, site.id]);

  // A selection that no longer exists (undo of an add, deleted elsewhere) clears itself.
  useEffect(() => {
    if (selected && content && !content.sections.some((s) => s.id === selected)) setSelected(null);
  }, [content, selected]);

  const peers = usePeers(sd.presence);
  const labelFor = useCallback(
    (id: string) => {
      const s = content?.sections.find((x) => x.id === id);
      return s ? (REGISTRY[s.type as SectionType]?.label ?? s.type) : "a section";
    },
    [content],
  );

  const sectionsY = useMemo(() => (doc ? roots(doc).sections : null), [doc]);
  // Stable: draw-in completion must not restart the animation effect.
  const onDrawn = useCallback(() => setDrawIn(null), []);
  const current = content?.sections.find((s) => s.id === selected) ?? null;
  const count = content?.sections.length ?? 0;

  /** One change that is always an undo step of its own, however fast the next one follows. */
  const step: typeof change = (fn) => {
    sd.stopCapturing();
    change(fn);
    sd.stopCapturing();
  };

  const remove = useCallback(
    (id: string) => {
      const s = content?.sections.find((x) => x.id === id);
      sd.stopCapturing();
      change((r) => deleteSection(r, id));
      setSelected(null);
      const label = s ? (REGISTRY[s.type as SectionType]?.label ?? s.type) : "Section";
      setToast({ message: `Deleted ${label}.`, action: { label: "Undo", run: sd.undo } });
    },
    [change, content, sd],
  );

  const duplicate = useCallback(
    (id: string) => {
      if (count >= MAX_SECTIONS) return;
      let copy: string | null = null;
      sd.stopCapturing();
      change((r) => {
        copy = duplicateSection(r, id);
      });
      if (copy) {
        setSelected(copy);
        setDrawIn(copy);
      }
    },
    [change, count, sd],
  );

  function add(type: SectionType) {
    if (!doc || count >= MAX_SECTIONS) return;
    const section = newSection(type);
    sd.stopCapturing();
    change((r) => {
      const at = selected ? sectionIndex(r, selected) + 1 : type === "footer" || !r.sections.length ? r.sections.length : footerIndex(r);
      insertSection(r, section, at);
    });
    setPanel("layers");
    setSelected(section.id);
    setDrawIn(section.id);
  }

  function footerIndex(r: ReturnType<typeof roots>): number {
    const last = r.sections.length - 1;
    return r.sections.get(last)?.get("type") === "footer" ? last : r.sections.length;
  }

  useEffect(() => {
    if (!invite) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setInvite(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [invite]);

  // Keyboard: ⌘Z / ⌘⇧Z / Ctrl+Y, Esc deselects, Delete removes the selected section.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (preview) return; // the preview is read-only: no shortcut changes the hidden page
      const mod = e.metaKey || e.ctrlKey;
      if (mod && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) sd.redo();
        else sd.undo();
        return;
      }
      if (mod && e.key.toLowerCase() === "y") {
        e.preventDefault();
        sd.redo();
        return;
      }
      if (isTyping(e.target) || publishing || preview) return;
      if (e.key === "Escape") setSelected(null);
      if ((e.key === "Delete" || e.key === "Backspace") && selected) {
        e.preventDefault();
        remove(selected);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [sd, selected, publishing, remove, preview]);

  // L5: restoring is a local edit (synced to everyone, one undo step), after saving the current
  // state as "Before restore" so it stays in the history too.
  async function restore(snap: SnapshotContent) {
    if (restoring) return;
    setRestoring(true);
    try {
      // Unsaved typing reaches the server first, so "Before restore" really is the page as it was.
      if (!(await sd.flush())) throw new Error("Your latest edits aren't saved yet. Try again in a moment.");
      // Out of "Before restore" snapshots this hour (429): restore anyway, it's still one undo step.
      await api(`/sites/${site.id}/snapshots`, { method: "POST" }).catch((err: unknown) => {
        if (!(err instanceof ApiError && err.status === 429)) throw err;
      });
    } catch (err) {
      setToast({ message: err instanceof Error && !("code" in err) ? err.message : errorMessage(err), tone: "error" });
      setRestoring(false);
      return;
    }
    setRestoring(false);
    sd.stopCapturing();
    change((r) => replaceContent(r, snap.content as unknown as SiteContent));
    sd.stopCapturing();
    setPreview(null);
    setPanel("layers");
    setSelected(null);
    setToast({ message: `Restored “${snap.label}”.`, action: { label: "Undo", run: sd.undo } });
  }

  async function unpublish() {
    try {
      await api(`/sites/${site.id}/unpublish`, { method: "POST" });
      setPublished(false);
      setToast({ message: `Unpublished: /s/${slug} now shows “not published”.` });
    } catch (err) {
      setToast({ message: errorMessage(err), tone: "error" });
    }
  }

  if (sd.status === "error")
    return (
      <div className="grid min-h-dvh place-items-center bg-desk p-6 text-center">
        <div>
          <p className="text-lg font-bold">{sd.error}</p>
          <Link href="/sites" className="mt-3 inline-block font-semibold text-guide">
            Back to your sites
          </Link>
        </div>
      </div>
    );

  if (!content || !sectionsY || wide === null)
    return (
      <div className="bp-grid grid min-h-dvh place-items-center" role="status">
        <p className="font-mono text-xs text-muted">Opening {site.name}…</p>
      </div>
    );

  if (!wide)
    return (
      <div className="min-h-dvh bg-desk">
        <div className="sticky top-0 z-30 flex items-center gap-3 border-b border-line bg-paper px-4 py-3">
          <Link href="/sites" className="text-sm font-semibold text-guide no-underline">
            ← Sites
          </Link>
          <p className="min-w-0 flex-1 truncate text-sm">
            <b>{site.name}</b> · preview
          </p>
        </div>
        <p className="border-b border-line bg-guide-soft px-4 py-2.5 text-sm text-ink-2">
          The editor needs a screen at least 1024 px wide. Here&apos;s a live preview; open this page on a desktop to edit.
        </p>
        <SiteRenderer content={content} as="div" outline />
      </div>
    );

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-desk">
      <TopBar
        name={content.site.name || site.name}
        siteId={site.id}
        slug={slug}
        published={published}
        dirty={dirty}
        editingAs={`${me.name} · ${site.role === "owner" ? "Owner" : "Editor"}`}
        presence={<PresenceList peers={peers} meId={me.id} labelFor={labelFor} />}
        teammate={teammate ? { name: teammate.name, open: openTeammate } : undefined}
        protectedSite={site.protected}
        save={sd.save}
        canUndo={sd.canUndo && !preview}
        canRedo={sd.canRedo && !preview}
        onUndo={sd.undo}
        onRedo={sd.redo}
        historyOpen={panel === "history"}
        onHistory={() => {
          setPreview(null);
          setPanel((p) => (p === "history" ? "layers" : "history"));
        }}
        width={width}
        onWidth={setWidth}
        onPublish={() => setPublishing(true)}
        publishDisabled={!!preview}
        onUnpublish={unpublish}
      />
      <div className="grid min-h-0 flex-1 grid-cols-[236px_minmax(0,1fr)_300px]">
        <aside className="min-h-0 border-r border-line bg-paper" aria-label="Layers">
          {panel === "history" ? (
            <History
              siteId={site.id}
              previewing={preview?.id ?? null}
              onPreview={setPreview}
              onClose={() => {
                setPreview(null);
                setPanel("layers");
              }}
            />
          ) : panel === "library" ? (
            <Library onPick={add} onClose={() => setPanel("layers")} below={selected} />
          ) : (
            <Layers
              sections={content.sections}
              selected={selected}
              onSelect={setSelected}
              onMove={(from, to) => {
                sd.stopCapturing();
                change((r) => moveSection(r, from, to));
              }}
              onDuplicate={duplicate}
              onDelete={remove}
              onAdd={() => setPanel("library")}
              atMax={count >= MAX_SECTIONS}
              comments={notes.open}
            />
          )}
        </aside>
        <main id="main" className="min-h-0" aria-label={preview ? "Version preview" : "Canvas"}>
          {preview ? (
            <div className="flex h-full flex-col">
              <div className="flex flex-wrap items-center gap-3 border-b border-line bg-guide-soft px-4 py-2.5" role="status">
                <p className="min-w-0 flex-1 text-sm text-ink-2">
                  Previewing <b className="text-ink">{preview.label}</b>, read-only. Restoring replaces the page for everyone editing; you can undo it.
                </p>
                <button type="button" onClick={() => setPreview(null)} className="min-h-9 rounded-[3px] border border-line bg-paper px-3 text-sm font-semibold text-ink-2 hover:border-guide">
                  Back to editing
                </button>
                <button
                  type="button"
                  onClick={() => restore(preview)}
                  disabled={restoring}
                  className="min-h-9 rounded-[3px] bg-guide px-3 text-sm font-bold text-white hover:bg-guide-hover disabled:opacity-60"
                >
                  {restoring ? "Restoring…" : "Restore this version"}
                </button>
              </div>
              <div className="bp-grid min-h-0 flex-1 overflow-auto px-6 py-8">
                <div className="mx-auto max-w-[1280px] bg-paper shadow-[0_1px_2px_rgba(27,27,47,.08)]">
                  <SiteRenderer content={preview.content as unknown as SiteContent} as="div" />
                </div>
              </div>
            </div>
          ) : (
          <Canvas
            content={content}
            sections={sectionsY}
            width={width}
            selected={selected}
            onSelect={setSelected}
            drawIn={drawIn}
            onDrawn={onDrawn}
            doc={doc!}
            presence={sd.presence}
            peers={peers}
            labelFor={labelFor}
            comments={notes.open}
            onComments={(id) => {
              setSelected(id);
              setTab("content"); // where the thread is
              setThread((t) => ({ id, n: (t?.n ?? 0) + 1 }));
            }}
          />
          )}
        </main>
        <aside className="relative min-h-0 overflow-y-auto border-l border-line bg-paper" aria-label="Inspector">
          {preview ? (
            <p className="p-4 text-sm text-ink-2">You&apos;re previewing an older version. Go back to editing to change the page.</p>
          ) : current ? (
            <>
              <Inspector
                key={current.id}
                section={current}
                siteId={site.id}
                ai={site.ai_copy}
                theme={content.site.theme}
                tab={tab}
                onTab={setTab}
                near={{ above: content.sections[content.sections.indexOf(current) - 1], below: content.sections[content.sections.indexOf(current) + 1] }}
                change={change}
                looks={{ styles: content.site.styles ?? [], sections: content.sections, step }}
                onDuplicate={() => duplicate(current.id)}
                onDelete={() => remove(current.id)}
                comments={
                  <Comments
                    key={`c-${current.id}`}
                    sectionId={current.id}
                    comments={notes.comments}
                    onPost={notes.post}
                    onResolve={notes.resolve}
                    open={thread?.id === current.id ? thread.n : 0}
                  />
                }
              />
            </>
          ) : (
            <ThemePanel theme={content.site.theme} onChange={(values) =>
                change((r) => {
                  for (const [k, v] of Object.entries(values)) setTheme(r, k as ThemeKey, v);
                })
              } />
          )}
        </aside>
      </div>

      {publishing && (
        <PublishDialog
          siteId={site.id}
          slug={slug}
          published={published}
          protectedSite={site.protected}
          content={content}
          onClose={() => setPublishing(false)}
          onSaved={sd.flush}
          onPublish={async (seo) => {
            sd.stopCapturing();
            change((r) => setSeo(r, seo));
            const ok = await sd.flush();
            return ok;
          }}
          onDone={(res) => {
            setPublished(true);
            setDirty(false);
            setSlug(res.slug);
          }}
          onInvalid={(id, message) => {
            setPublishing(false);
            setSelected(id);
            setToast({ message, tone: "error" });
          }}
        />
      )}

      {invite && teammate && (
        // Top right of the canvas, under the top bar: clear of the inspector and of the toasts.
        <aside className="pc-rise fixed right-[316px] top-[64px] z-40 w-[300px] rounded-[4px] border border-line bg-paper p-4 shadow-xl" aria-labelledby="together-h">
          <h2 id="together-h" className="text-sm font-bold">
            Edit together, live
          </h2>
          <p className="mt-1 text-sm text-ink-2">
            Open a second tab as {teammate.name.split(" ")[0]}, put the two side by side, and type into the same headline.
          </p>
          <div className="mt-3 flex gap-2">
            <button type="button" onClick={openTeammate} className="min-h-9 flex-1 rounded-[3px] bg-guide px-3 text-sm font-bold text-white hover:bg-guide-hover">
              Open as {teammate.name.split(" ")[0]}
            </button>
            <button type="button" onClick={() => setInvite(false)} className="min-h-9 rounded-[3px] border border-line px-3 text-sm font-semibold text-ink-2 hover:border-guide">
              Later
            </button>
          </div>
        </aside>
      )}

      {toast && (
        <div
          role="status"
          className={`pc-rise fixed bottom-5 left-1/2 z-50 flex -translate-x-1/2 items-center gap-3 rounded-[4px] px-4 py-2.5 text-sm shadow-xl ${
            toast.tone === "error" ? "bg-coral text-ink" : "bg-ink text-white"
          }`}
        >
          {toast.message}
          {toast.action && (
            <button
              type="button"
              className="font-bold text-[#a5b4fc] underline-offset-2 hover:underline"
              onClick={() => {
                toast.action?.run();
                setToast(null);
              }}
            >
              {toast.action.label}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
