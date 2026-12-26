"use client";

import { type ReactNode, useState } from "react";
import { ColourInput } from "@/components/editor/ColourInput";
import { EdgesPanel } from "@/components/editor/EdgesPanel";
import { ImageField } from "@/components/editor/ImageField";
import { type LooksContext, LooksPanel } from "@/components/editor/LooksPanel";
import { MovementGroup } from "@/components/editor/MovementGroup";
import type { Json, roots, SectionJson } from "@/lib/doc/model";
import { replaceDesign, setDesign } from "@/lib/doc/ops";
import { mix, normaliseTheme, paletteOf } from "@/lib/themes";
import { DEFAULT_SHADE, type Design, DESIGN_FLAGS, DESIGN_RANGES, type DesignKey, ground, HIDEABLE, offers, reads, takesBackground } from "@/sections/design";
import type { SectionType } from "@/sections/types";

/** The sections right above and below. */
export type Near = { above?: SectionJson; below?: SectionJson };
export type SetDesign = (values: { [K in DesignKey]?: Design[K] | undefined }) => void;
type Change = (fn: (r: ReturnType<typeof roots>) => void) => void;

const lbl = "font-mono text-xs font-medium uppercase tracking-[0.08em] text-muted";
const COPIED = "pc-copied-design";

const FLAG_LABELS: Partial<Record<(typeof DESIGN_FLAGS)[number], string>> = {
  hideKicker: "Small line above the heading",
  hideHeading: "Heading",
  hideText: "Text under the heading",
  hideButtons: "Buttons",
  hidePhotos: "Photo",
  hideIcons: "Icons",
  hidePrices: "Prices and details",
  hideCaptions: "Captions",
  hidePhone: "On phones",
  hideDesktop: "On computers",
};
const FOCUS: [string, string][] = [["center", "Middle"], ["top", "Top"], ["bottom", "Bottom"], ["left", "Left"], ["right", "Right"]];

/** How this one section looks (sections/design.ts). Nothing here has to be touched: all of it starts on Auto. */
export function DesignPanel({ section, siteId, theme, change, near, looks }: { section: SectionJson; siteId: string; theme: Record<string, unknown> | undefined; change: Change; near?: Near; looks: LooksContext }) {
  const d = (section.props.design ?? {}) as Design;
  const can = offers(section.type);
  const p = paletteOf(normaliseTheme(theme));
  const set = (values: { [K in DesignKey]?: Design[K] | undefined }) => change((r) => setDesign(r, section.id, values as Record<string, Json | undefined>));
  const own = takesBackground(section.type, section.variant);
  const [copied, setCopied] = useState(false);

  const slider = (key: keyof typeof DESIGN_RANGES, label: string, start: number, unit = "", step = 1) => (
    <Slider label={label} unit={unit} step={step} range={DESIGN_RANGES[key]} start={start} value={d[key] ?? null} onChange={(v) => set({ [key]: v ?? undefined })} />
  );
  const choice = (key: DesignKey, label: string, options: [string, string][]) => (
    <Choice label={label} options={options} value={String(d[key] || "")} onChange={(v) => set({ [key]: v || undefined })} />
  );
  const count = (key: "cols" | "colsPhone", label: string) => (
    <Choice
      label={label}
      options={Array.from({ length: DESIGN_RANGES[key][1] }, (_, i) => [String(i + 1), String(i + 1)])}
      value={String(d[key] ?? "")}
      onChange={(v) => set({ [key]: v ? Number(v) : undefined })}
    />
  );
  const hex = (key: "bgColour" | "bgColour2" | "headColour" | "textColour" | "cardColour" | "btnColour", label: string, shown: string, hint?: string) => (
    <ColourInput label={label} hint={hint} value={d[key] ?? ""} shown={shown} onChange={(v) => set({ [key]: v })} onAuto={() => set({ [key]: undefined })} />
  );

  const under = (own ? ground(d) : undefined) ?? [section.props.tone === "accent" ? p.accent : section.props.tone === "surface" ? p.surface : p.bg];
  // Two ends so far apart that neither black nor white reads on both.
  const torn = under.length > 1 && Math.max(reads("#000000", under), reads("#ffffff", under)) < 4.5;
  const faint = own && ((d.headColour && reads(d.headColour, under) < 3) || (d.textColour && reads(d.textColour, under) < 4.5));
  const flags = HIDEABLE[section.type as SectionType] ?? [];

  return (
    <div className="grid gap-2 p-4">
      <p className="mb-1 text-xs text-ink-2">Everything starts on Auto and follows your site&apos;s colours. Change only what you want.</p>

      <LooksPanel section={section} theme={theme} {...looks} />

      <Group title="Background" open>
        {own ? (
          <>
            <Choice
              label="Fill"
              auto="Auto"
              options={[["colour", "Colour"], ["fade", "Fade"], ["photo", "Photo"]]}
              value={d.bg ?? ""}
              onChange={(v) =>
                set({
                  bg: v || undefined,
                  // Start from the site's own colours, so choosing a fill never jumps to something odd.
                  ...((v === "colour" || v === "fade") && !d.bgColour ? { bgColour: p.surface } : {}),
                  ...(v === "fade" && !d.bgColour2 ? { bgColour2: mix(p.surface, p.accent, 0.3) } : {}),
                })
              }
            />
            {(d.bg === "colour" || d.bg === "fade") && <ColourInput label={d.bg === "fade" ? "From" : "Colour"} value={d.bgColour ?? ""} shown={p.bg} onChange={(v) => set({ bgColour: v })} />}
            {d.bg === "fade" && (
              <>
                <ColourInput label="To" value={d.bgColour2 ?? ""} shown={p.accent} onChange={(v) => set({ bgColour2: v })} />
                {torn && !d.textColour && (
                  <p role="status" className="rounded-[3px] border border-coral/40 bg-coral/10 px-2.5 py-2 text-xs text-coral-ink">
                    These two colours are far apart, so some text may be hard to read. Two light or two dark colours work best.
                  </p>
                )}
                {choice("bgDirection", "Direction", [["down", "Down"], ["right", "Across"], ["diagonal", "Corner"]])}
              </>
            )}
            {d.bg === "photo" && (
              <>
                <ImageField siteId={siteId} label="Background photo" url={d.bgPhoto?.url ?? ""} alt="" decorative onChange={(next) => set({ bgPhoto: next.url ? { url: next.url } : undefined })} />
                <Choice label="Tint" auto={null} options={[["dark", "Dark"], ["light", "Light"]]} value={d.bgTint || "dark"} onChange={(v) => set({ bgTint: v })} />
                {slider("bgShade", "Tint strength", DEFAULT_SHADE, "%")}
                {choice("bgFocus", "Show which part", FOCUS)}
              </>
            )}
          </>
        ) : (
          <p className="text-xs text-ink-2">This layout already fills the section with its own photo. Pick another layout to set a background.</p>
        )}
      </Group>

      <Group title="Text">
        {hex("headColour", "Heading colour", p.ink)}
        {hex("textColour", "Text colour", p.muted)}
        {hex("cardColour", "Card colour", p.surface, "boxes and cards")}
        {faint && (
          <p role="status" className="rounded-[3px] border border-coral/40 bg-coral/10 px-2.5 py-2 text-xs text-coral-ink">
            This may be hard to read on this background. You can keep it, or press Auto.
          </p>
        )}
        {slider("headSize", "Heading size", 100, "%", 5)}
        {slider("textSize", "Text size", 100, "%", 5)}
        {can.align && choice("align", "Line up", [["left", "Left"], ["center", "Centre"], ["right", "Right"]])}
      </Group>

      <Group title="Space">
        {can.height && slider("height", "At least this tall", 60, "% of the screen", 5)}
        {slider("padTop", "Space above", section.type === "nav" ? 18 : 96, " px", 4)}
        {slider("padBottom", "Space below", section.type === "nav" ? 18 : 96, " px", 4)}
        {slider("width", "Content width", 1120, " px", 20)}
        {can.grid && slider("gap", "Gap between items", 20, " px", 2)}
      </Group>

      {can.grid && (
        <Group title="Columns">
          {count("cols", "On computers")}
          {count("colsPhone", "On phones")}
        </Group>
      )}

      {can.photos && (
        <Group title="Photos">
          {can.photoShape && choice("photoShape", "Shape", [["natural", "As taken"], ["wide", "Wide"], ["standard", "4:3"], ["square", "Square"], ["tall", "Tall"], ["circle", "Circle"]])}
          {can.photoShape && d.photoShape !== "circle" && slider("photoRadius", "Rounded corners", 12, " px", 2)}
          {choice("photoFocus", "Show which part", FOCUS)}
        </Group>
      )}

      <EdgesPanel section={section} palette={p} near={near} set={set} />

      {can.buttons && (
        <Group title="Buttons">
          {hex("btnColour", "Button colour", p.accent)}
          {choice("btnStyle", "Style", [["filled", "Filled"], ["outline", "Outline"], ["link", "Just text"]])}
          {choice("btnShape", "Shape", [["square", "Square"], ["soft", "Soft"], ["pill", "Pill"]])}
          {choice("btnSize", "Size", [["small", "Small"], ["medium", "Medium"], ["large", "Large"]])}
        </Group>
      )}

      <MovementGroup key={section.id} section={section} set={set} />

      <Group title="Show or hide">
        {[...flags, "hidePhone" as const, "hideDesktop" as const].map((f) => (
          <label key={f} className="flex items-center gap-2 text-[13px]">
            <input type="checkbox" checked={!d[f]} onChange={(e) => set({ [f]: e.target.checked ? undefined : true })} className="h-4 w-4 accent-[#4338CA]" />
            {FLAG_LABELS[f]}
          </label>
        ))}
        {d.hidePhone && d.hideDesktop && <p className="text-xs text-coral-ink">This section is hidden everywhere.</p>}
      </Group>

      <div className="mt-2 grid grid-cols-2 gap-2 border-t border-line pt-4">
        <button
          type="button"
          disabled={!section.props.design}
          onClick={() => {
            localStorage.setItem(COPIED, JSON.stringify({ siteId, design: d }));
            setCopied(true);
          }}
          className="rounded-[3px] border border-line bg-paper px-3 py-2 text-xs font-semibold hover:border-guide disabled:opacity-50"
        >
          {copied ? "Look copied" : "Copy this look"}
        </button>
        <button
          type="button"
          onClick={() => {
            const saved = localStorage.getItem(COPIED);
            if (!saved) return;
            // A photo belongs to the site it was uploaded to, so to another site only template photos travel.
            const from = JSON.parse(saved) as { siteId?: string; design?: Design };
            const { bgPhoto, ...rest } = from.design ?? {};
            const travels = bgPhoto && (from.siteId === siteId || bgPhoto.url.startsWith("/templates/"));
            const look = travels ? { ...rest, bgPhoto } : rest;
            change((r) => replaceDesign(r, section.id, look as Record<string, Json>));
          }}
          className="rounded-[3px] border border-line bg-paper px-3 py-2 text-xs font-semibold hover:border-guide"
        >
          Paste a look
        </button>
        <button
          type="button"
          disabled={!section.props.design}
          onClick={() => change((r) => replaceDesign(r, section.id))}
          className="col-span-2 rounded-[3px] border border-coral/50 px-3 py-2 text-xs font-semibold text-coral-ink hover:bg-coral/10 disabled:opacity-50"
        >
          Reset to Auto
        </button>
      </div>
    </div>
  );
}

export function Group({ title, open = false, children }: { title: string; open?: boolean; children: ReactNode }) {
  return (
    <details open={open} className="group rounded-[3px] border border-line bg-paper">
      <summary className="flex cursor-pointer list-none items-center justify-between px-3 py-2.5 text-[13px] font-semibold">
        {title}
        <span aria-hidden="true" className="text-muted transition group-open:rotate-180">
          ⌄
        </span>
      </summary>
      <div className="grid gap-4 border-t border-line p-3">{children}</div>
    </details>
  );
}

/** `auto`: the label of the "leave it to us" option, or null when there is always a choice. */
export function Choice({ label, options, value, onChange, auto = "Auto" }: { label: string; options: [string, string][]; value: string; onChange: (v: string) => void; auto?: string | null }) {
  const all = auto === null ? options : [["", auto] as [string, string], ...options];
  return (
    <fieldset className="min-w-0">
      <legend className={lbl}>{label}</legend>
      <div className="mt-1 flex flex-wrap gap-1">
        {all.map(([v, name]) => (
          <button
            key={v}
            type="button"
            aria-pressed={v === value}
            onClick={() => onChange(v)}
            className={`min-h-8 flex-1 whitespace-nowrap rounded-[3px] border px-2 text-xs font-medium ${v === value ? "border-guide bg-guide text-white" : "border-line bg-paper text-ink-2 hover:border-guide/60"}`}
          >
            {name}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

export function Slider({
  label,
  unit,
  range: [min, max],
  start,
  step,
  value,
  onChange,
}: {
  label: string;
  unit: string;
  range: readonly [number, number];
  /** Where the handle rests while the setting is on Auto. */
  start: number;
  step: number;
  value: number | null;
  onChange: (v: number | null) => void;
}) {
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <span className={lbl}>{label}</span>
        {value === null ? (
          <span className="font-mono text-xs text-muted">Auto</span>
        ) : (
          <button type="button" onClick={() => onChange(null)} aria-label={`${label}: back to Auto`} className="font-mono text-xs text-guide hover:underline">
            {value}
            {unit} · Auto?
          </button>
        )}
      </div>
      <input
        type="range"
        aria-label={label}
        aria-valuetext={value === null ? "Auto" : `${value}${unit}`}
        min={min}
        max={max}
        step={step}
        value={value ?? start}
        onChange={(e) => onChange(Number(e.target.value))}
        // Pressing the handle where it rests changes nothing, yet it means "this much, please".
        onPointerUp={(e) => value === null && onChange(Number(e.currentTarget.value))}
        className={`mt-1 block w-full accent-[#4338CA] ${value === null ? "opacity-50" : ""}`}
      />
    </div>
  );
}
