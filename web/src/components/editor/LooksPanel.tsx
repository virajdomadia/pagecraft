"use client";

import { type CSSProperties, useState } from "react";
import { newId, type roots, type SavedStyle, type SectionJson } from "@/lib/doc/model";
import { addStyle, removeStyle, renameStyle, setStyleLook, wearLook } from "@/lib/doc/ops";
import { normaliseTheme, type Palette, paletteOf, RADIUS_PX, type Theme, themeVars } from "@/lib/themes";
import { drawDesign, takesBackground } from "@/sections/design";
import { dress, isPlain, type Look, lookOf, LOOKS, MAX_STYLE_NAME, MAX_STYLES, readyLook, styleSchema, wears } from "@/sections/looks";

export type LooksContext = {
  styles: SavedStyle[];
  sections: SectionJson[];
  /** A change that is one undo step of its own. */
  step: (fn: (r: ReturnType<typeof roots>) => void) => void;
};

const lbl = "font-mono text-xs font-medium uppercase tracking-[0.08em] text-muted";
const small = "rounded-[3px] border border-line bg-paper px-2 py-1.5 text-xs font-semibold hover:border-guide disabled:opacity-50";
const field = "block w-full min-w-0 rounded-[3px] border border-line bg-paper px-2 py-1.5 text-[13px] outline-none focus:border-guide focus:ring-2 focus:ring-guide-soft";

/** The top of the Design tab: ready-made looks, and the owner's own saved ones. */
export function LooksPanel({ section, theme: raw, styles, sections, step }: LooksContext & { section: SectionJson; theme: Record<string, unknown> | undefined }) {
  const theme = normaliseTheme(raw);
  const p = paletteOf(theme);
  const [naming, setNaming] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [said, setSaid] = useState("");

  const wear = (look: Look) => {
    setSaid("");
    step((r) => wearLook(r, section.id, dress(section, look, p)));
  };
  const look = lookOf(section, p);
  // Another editor's copy of the document may hold anything; only a whole style is offered.
  const saved = styles.filter((s) => styleSchema.safeParse(s).success);
  const full = styles.length >= MAX_STYLES;
  const save = () => {
    const name = naming?.trim();
    if (!name || full) return;
    step((r) => addStyle(r, { id: newId("i"), name, ...look } as SavedStyle));
    setNaming(null);
    setSaid(`Saved “${name}”.`);
  };

  return (
    <div className="mb-1 grid gap-4">
      <fieldset className="min-w-0">
        <legend className={lbl}>Looks</legend>
        <div className="mt-1.5 grid grid-cols-4 gap-1.5">
          {LOOKS.map((l) => {
            const ready = readyLook(l, p, section);
            const on = wears(section, ready, p);
            return (
              <button
                key={l.key}
                type="button"
                aria-pressed={on}
                onClick={() => !on && wear(ready)}
                className={`grid content-start gap-1 rounded-[3px] border p-1 text-center transition ${on ? "border-guide bg-guide-soft" : "border-line bg-paper hover:border-guide/60"}`}
              >
                <Preview look={ready} theme={theme} p={p} />
                <span className="text-[11px] font-semibold leading-tight">{l.name}</span>
              </button>
            );
          })}
        </div>
        {!takesBackground(section.type, section.variant) && (
          <p className="mt-1.5 text-xs text-ink-2">This layout is filled by its own photo, so a look changes only its buttons, sizes and space.</p>
        )}
      </fieldset>

      <section aria-label="Your saved styles" className="min-w-0">
        <h3 className={`${lbl} flex justify-between`}>
          Your saved styles
          {styles.length > 0 && (
            <span>
              {styles.length}/{MAX_STYLES}
            </span>
          )}
        </h3>
        {saved.length > 0 && (
          <ul className="mt-1.5 grid gap-1.5">
            {saved.map((s) => (
              <StyleRow
                key={s.id}
                style={s}
                theme={theme}
                p={p}
                on={wears(section, s, p)}
                same={isSame(look, s)}
                open={open === s.id}
                onOpen={() => setOpen(open === s.id ? null : s.id)}
                onUse={() => wear(s)}
                onAll={() => {
                  step((r) => {
                    for (const x of sections) wearLook(r, x.id, dress(x, s, p, true));
                  });
                  setSaid(`“${s.name}” is on all ${sections.length} sections. One undo puts them back.`);
                }}
                onUpdate={() => {
                  step((r) => setStyleLook(r, s.id, look as Pick<SavedStyle, "tone" | "design">));
                  setSaid(`“${s.name}” now looks like this section.`);
                }}
                onRename={(name) => step((r) => renameStyle(r, s.id, name))}
                onDelete={() => {
                  step((r) => removeStyle(r, s.id));
                  setSaid(`Deleted “${s.name}”. Sections that use it keep their look.`);
                }}
              />
            ))}
          </ul>
        )}
        {naming === null ? (
          <button
            type="button"
            disabled={full || isPlain(look)}
            onClick={() => setNaming(`My style ${styles.length + 1}`)}
            className="mt-1.5 w-full rounded-[3px] border border-dashed border-line px-2 py-1.5 text-xs font-semibold text-ink-2 hover:border-guide hover:text-guide disabled:opacity-60"
          >
            {full ? `${MAX_STYLES} is the most. Delete one to save another` : isPlain(look) ? "Change this section's look to save it" : "+ Save this section's look"}
          </button>
        ) : (
          <NameForm label="Name this style" action="Save" value={naming} onChange={setNaming} onSubmit={save} onCancel={() => setNaming(null)} />
        )}
        <p role="status" className="text-xs text-ink-2 [&:not(:empty)]:mt-1.5">
          {said}
        </p>
      </section>
    </div>
  );
}

const isSame = (a: Look, b: Look) =>
  (a.tone ?? "default") === (b.tone ?? "default") &&
  Object.keys({ ...a.design, ...b.design }).every((k) => JSON.stringify(a.design[k as "bg"]) === JSON.stringify(b.design[k as "bg"]));

function NameForm({ label, action, value, onChange, onSubmit, onCancel }: { label: string; action: string; value: string; onChange: (v: string) => void; onSubmit: () => void; onCancel: () => void }) {
  return (
    <form
      className="mt-1.5 grid grid-cols-[minmax(0,1fr)_auto_auto] gap-1.5"
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit();
      }}
      onKeyDown={(e) => e.key === "Escape" && onCancel()}
    >
      <input
        aria-label={label}
        className={field}
        value={value}
        maxLength={MAX_STYLE_NAME}
        autoFocus
        onFocus={(e) => e.currentTarget.select()}
        onChange={(e) => onChange(e.target.value)}
      />
      <button type="submit" disabled={!value.trim()} className="rounded-[3px] bg-guide px-2.5 text-xs font-bold text-white hover:bg-guide-hover disabled:opacity-50">
        {action}
      </button>
      <button type="button" onClick={onCancel} className={small}>
        Cancel
      </button>
    </form>
  );
}

function StyleRow({
  style,
  theme,
  p,
  on,
  same,
  open,
  onOpen,
  onUse,
  onAll,
  onUpdate,
  onRename,
  onDelete,
}: {
  style: SavedStyle;
  theme: Theme;
  p: Palette;
  /** The section already looks like this. */
  on: boolean;
  /** The style is exactly this section's look, so there is nothing to update. */
  same: boolean;
  open: boolean;
  onOpen: () => void;
  onUse: () => void;
  onAll: () => void;
  onUpdate: () => void;
  onRename: (name: string) => void;
  onDelete: () => void;
}) {
  const [name, setName] = useState<string | null>(null);
  return (
    <li className={`min-w-0 rounded-[3px] border ${on ? "border-guide bg-guide-soft" : "border-line bg-paper"}`}>
      <div className="flex items-center">
        <button type="button" aria-pressed={on} onClick={() => !on && onUse()} className="flex min-w-0 flex-1 items-center gap-2 p-1 text-left hover:text-guide">
          <span className="w-14 shrink-0">
            <Preview look={style} theme={theme} p={p} />
          </span>
          <span className="min-w-0 flex-1 truncate text-[13px] font-semibold">{style.name || "Unnamed"}</span>
        </button>
        <button type="button" aria-expanded={open} aria-label={`More for ${style.name || "this style"}`} onClick={onOpen} className="grid h-9 w-9 shrink-0 place-items-center rounded-[3px] text-ink-2 hover:text-guide">
          <span aria-hidden="true">⋯</span>
        </button>
      </div>
      {open && (
        <div className="border-t border-line p-2">
          {name === null ? (
            <div className="grid grid-cols-2 gap-1.5">
              <button type="button" onClick={onAll} className={`${small} col-span-2`}>
                Use on all sections
              </button>
              <button type="button" disabled={same} onClick={onUpdate} className={`${small} col-span-2`}>
                {same ? "Matches this section" : "Update from this section"}
              </button>
              <button type="button" onClick={() => setName(style.name)} className={small}>
                Rename
              </button>
              <button type="button" onClick={onDelete} className="rounded-[3px] border border-coral/50 px-2 py-1.5 text-xs font-semibold text-coral-ink hover:bg-coral/10">
                Delete
              </button>
            </div>
          ) : (
            <NameForm
              label="New name"
              action="Save"
              value={name}
              onChange={setName}
              onCancel={() => setName(null)}
              onSubmit={() => {
                if (!name.trim()) return;
                if (name.trim() !== style.name) onRename(name.trim());
                setName(null);
              }}
            />
          )}
        </div>
      )}
    </li>
  );
}

/** A look in miniature: heading, a line of text, two cards and a button, drawn by the page's own rules. */
function Preview({ look, theme, p }: { look: Look; theme: Theme; p: Palette }) {
  // A section type that takes every kind of setting.
  const drawn = drawDesign(look.design, "pricing", "cards");
  const vars: Record<string, string> = {
    ...themeVars(theme),
    background: look.tone === "surface" ? p.surface : p.bg,
    ...(drawn.style as Record<string, string>),
  };
  const d = look.design;
  const outline = d.btnStyle === "outline" || d.btnStyle === "link";
  const btn = d.btnColour || p.accent;
  const size = (d.headSize ?? 100) / 100;
  const card: CSSProperties = {
    flex: 1,
    height: 9,
    borderRadius: Math.min(3, parseInt(RADIUS_PX[theme.radius].box)),
    border: "1px solid var(--pc-line)",
    background: `var(--d-card, ${drawn.ownGround ? "var(--pc-surface)" : "var(--pc-bg)"})`,
  };
  const middle = d.align === "center" ? "center" : d.align === "right" ? "flex-end" : "flex-start";
  const gap = Math.max(2, Math.round((d.padTop ?? 96) / 24));
  return (
    <span
      aria-hidden="true"
      className="relative flex h-12 flex-col justify-center overflow-hidden rounded-[2px] border border-line/70"
      style={{ color: "var(--pc-ink)", ...(vars as CSSProperties), gap, paddingInline: 6, alignItems: middle }}
    >
      {drawn.photo && (
        <>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={drawn.photo.url} alt="" loading="lazy" className="absolute inset-0 h-full w-full object-cover" style={{ objectPosition: drawn.photo.focus }} />
          <span className="absolute inset-0" style={{ background: drawn.photo.shade }} />
        </>
      )}
      <span className="relative flex w-full items-center gap-1" style={{ justifyContent: d.align === "center" ? "center" : "space-between" }}>
        <span style={{ width: `${46 * size}%`, height: 4 * size, borderRadius: 1, background: "var(--d-head, var(--pc-ink))" }} />
        <span
          style={{
            width: d.btnSize === "small" ? 9 : 12,
            height: d.btnSize === "small" ? 4 : 6,
            borderRadius: `var(--d-btn-radius, var(--pc-btn-radius))`,
            background: outline ? "transparent" : btn,
            border: outline ? `1px solid ${d.btnColour || "currentColor"}` : 0,
          }}
        />
      </span>
      <span className="relative" style={{ width: "72%", height: 2, borderRadius: 1, background: "var(--d-text, var(--pc-muted))" }} />
      <span className="relative flex w-full" style={{ gap: Math.max(2, (d.gap ?? 20) / 7) }}>
        <span style={card} />
        <span style={card} />
      </span>
    </span>
  );
}
