"use client";

import { useRouter } from "next/navigation";
import { type DragEvent, useEffect, useRef, useState } from "react";
import { ApiError, errorMessage, toApiError, type ImportPreview, type SiteCard } from "@/lib/api";
import { tabHeaders } from "@/lib/tab-session";
import { useSlugCheck } from "@/lib/useSlugCheck";

const lbl = "font-mono text-xs font-medium uppercase tracking-[0.08em] text-muted";

async function send<T>(file: File, fields: Record<string, string>): Promise<T> {
  const body = new FormData();
  body.append("file", file);
  Object.entries(fields).forEach(([k, v]) => body.append(k, v));
  let res: Response;
  try {
    res = await fetch("/api/sites/import", { method: "POST", body, credentials: "same-origin", headers: tabHeaders() });
  } catch {
    throw new ApiError(0, "offline", "You seem to be offline. Check your connection");
  }
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as T;
}

/** A 422 `invalid_export` already names the section ("The Hero headline is 500 characters…"). */
function problem(err: unknown): { where: string | null; message: string } {
  if (err instanceof ApiError && err.code === "invalid_export") return { where: "That file can't be imported", message: err.message };
  return { where: null, message: errorMessage(err) };
}

/** S18 (D4): drop an export zip or its pagecraft.json, check it, pick the address, create. */
export function ImportDialog({ demo }: { demo: boolean }) {
  const router = useRouter();
  const ref = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [slug, setSlug] = useState("");
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState<"check" | "create" | null>(null);
  const [error, setError] = useState<{ where: string | null; message: string } | null>(null);
  const check = useSlugCheck(preview && !demo ? slug : "");

  useEffect(() => {
    const d = ref.current;
    if (open && d && !d.open) d.showModal();
  }, [open]);

  function reset() {
    setFile(null);
    setPreview(null);
    setError(null);
    setBusy(null);
  }

  async function pick(f: File | undefined) {
    if (!f) return;
    reset();
    setFile(f);
    setBusy("check");
    try {
      const p = await send<ImportPreview>(f, { dry_run: "true" });
      setPreview(p);
      setSlug(p.available ? p.slug : (p.suggestion ?? p.slug));
    } catch (err) {
      setError(problem(err));
    } finally {
      setBusy(null);
    }
  }

  async function create() {
    if (!file) return;
    setBusy("create");
    setError(null);
    try {
      const site = await send<SiteCard>(file, { slug });
      router.push(`/sites/${site.id}/edit`);
    } catch (err) {
      setBusy(null);
      if (err instanceof ApiError && typeof err.details.suggestion === "string") setSlug(err.details.suggestion);
      else setPreview(null); // not about the address: the preview no longer describes what happens
      setError(problem(err));
    }
  }

  function drop(e: DragEvent) {
    e.preventDefault();
    setOver(false);
    void pick(e.dataTransfer.files[0]);
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="inline-flex min-h-10 items-center rounded-[3px] border border-line bg-paper px-4 text-sm font-semibold hover:border-ink"
      >
        Import a site
      </button>
      {open && (
        <dialog
          ref={ref}
          onClose={() => {
            setOpen(false);
            reset();
          }}
          className="m-auto w-[min(520px,calc(100vw-32px))] rounded-[4px] border border-line bg-paper p-0 text-ink shadow-2xl backdrop:bg-ink/40"
          aria-labelledby="import-title"
        >
          <div className="grid grid-cols-[minmax(0,1fr)] gap-4 p-6">
            <div>
              <h2 id="import-title" className="text-[22px] font-extrabold tracking-tight">
                Import a site
              </h2>
              <p className="mt-1 text-sm text-ink-2">Drop a zip exported from Pagecraft, or just its pagecraft.json. You get a new draft with its own copies of the images.</p>
            </div>

            <label
              onDragOver={(e) => {
                e.preventDefault();
                setOver(true);
              }}
              onDragLeave={() => setOver(false)}
              onDrop={drop}
              className={`bp-grid grid min-h-32 cursor-pointer place-items-center rounded-[4px] border border-dashed px-4 py-6 text-center transition has-[:focus-visible]:border-guide has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-guide-soft has-[:focus-visible]:bg-guide-soft ${
                over ? "border-guide bg-guide-soft" : "border-guide/50 hover:border-guide"
              }`}
            >
              <input
                ref={input}
                type="file"
                accept=".zip,.json,application/zip,application/json"
                className="sr-only"
                onChange={(e) => void pick(e.target.files?.[0])}
              />
              <span>
                <span className="block font-semibold">{file ? file.name : "Drop the file here"}</span>
                <span className="mt-1 block text-sm text-ink-2">
                  {busy === "check" ? "Checking it…" : file ? "Or choose another file" : "Or click to choose one. Up to 4 MB."}
                </span>
              </span>
            </label>

            {error && (
              <div role="alert" className="rounded-[3px] border border-coral/50 bg-coral/10 px-3 py-2.5 text-sm">
                {error.where && <p className="font-semibold text-coral-ink">{error.where}</p>}
                <p className="text-ink">{error.message}</p>
              </div>
            )}

            {preview && (
              <div className="grid gap-3 rounded-[3px] border border-line p-3">
                <p className="text-sm">
                  <b>{preview.name}</b>
                  <span className="text-ink-2">
                    {" "}
                    with {preview.sections} sections and {preview.images} {preview.images === 1 ? "image" : "images"}
                  </span>
                </p>
                {file && !file.name.toLowerCase().endsWith(".zip") && (
                  <p className="text-sm text-ink-2">A bare pagecraft.json brings no pictures: they stay linked to the original site. Use the zip to copy them over.</p>
                )}
                {demo ? (
                  <p className="text-sm text-ink-2">Demo sites get a generated address, like the one you have.</p>
                ) : (
                <label className="block">
                  <span className={lbl}>Address</span>
                  <input
                    className="mt-1.5 block w-full rounded-[3px] border border-line bg-paper px-3 py-2 font-mono text-sm outline-none focus:border-guide focus:ring-2 focus:ring-guide-soft"
                    value={slug}
                    maxLength={40}
                    spellCheck={false}
                    onChange={(e) => setSlug(e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, ""))}
                  />
                  <span className="mt-1 block min-h-4 text-xs" aria-live="polite">
                    {!preview.available && slug === preview.suggestion ? (
                      <span className="text-ink-2">{preview.slug} is taken, so this is the nearest free address.</span>
                    ) : check.state === "bad" ? (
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
                    ) : null}
                  </span>
                </label>
                )}
              </div>
            )}

            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => ref.current?.close()} className="rounded-[3px] border border-line px-4 py-2 text-sm font-semibold hover:border-ink">
                Cancel
              </button>
              <button
                type="button"
                onClick={create}
                disabled={!preview || busy !== null || check.state === "bad" || check.state === "checking" || !slug}
                className="min-h-10 rounded-[3px] bg-guide px-4 text-sm font-bold text-white hover:bg-guide-hover disabled:bg-line disabled:text-ink-2"
              >
                {busy === "create" ? "Creating…" : "Create the site"}
              </button>
            </div>
          </div>
        </dialog>
      )}
    </>
  );
}
