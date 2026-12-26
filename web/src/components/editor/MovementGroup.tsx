"use client";

import { useEffect, useRef, useState } from "react";
import { Choice, Group } from "@/components/editor/DesignPanel";
import type { SectionJson } from "@/lib/doc/model";
import { type Design, drawDesign, offers, onAPhoto } from "@/sections/design";

/** What Play runs, in this order, and how long each needs (ms, at the calm speed). */
const PARTS = { in: 2900, words: 1000, back: 4800, hover: 1750 } as const;
type Part = keyof typeof PARTS;

/** Which parts this section has, from the same tokens the page is drawn with. */
export function partsOf(d: Design, type: string, variant: string): Part[] {
  const tokens = (drawDesign(d, type, variant).tokens ?? "").split(" ");
  return (Object.keys(PARTS) as Part[]).filter((p) => tokens.some((t) => t === p || t.startsWith(`${p}-`)));
}

/** How the section moves. On the canvas nothing moves by itself, so words stay put while they're edited. */
export function MovementGroup({ section, set }: { section: SectionJson; set: (values: Partial<Design>) => void }) {
  const d = (section.props.design ?? {}) as Design;
  const can = offers(section.type);
  const parts = partsOf(d, section.type, section.variant);
  const picked = useRef<Part | null>(null);
  const stop = useRef<() => void>(() => {});
  const [still, setStill] = useState(false);

  const play = (list: Part[]) => {
    stop.current();
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return setStill(true);
    const el = document.querySelector<HTMLElement>(`[data-section-id="${CSS.escape(section.id)}"] .pc-sec`);
    if (!el || !list.length) return;
    el.scrollIntoView({ block: "nearest", behavior: "smooth" });
    let timer = 0;
    const next = (i: number) => {
      el.removeAttribute("data-pc-play");
      if (i >= list.length) return;
      void el.offsetWidth; // so the same movement can start again
      el.setAttribute("data-pc-play", list[i]);
      timer = window.setTimeout(() => next(i + 1), PARTS[list[i]]);
    };
    stop.current = () => {
      clearTimeout(timer);
      el.removeAttribute("data-pc-play");
    };
    next(0);
  };

  // A pick plays once the canvas has drawn it; a teammate's or an undone change doesn't.
  useEffect(() => {
    const part = picked.current;
    picked.current = null;
    if (part) play(parts.includes(part) ? [part] : []);
  });
  useEffect(() => () => stop.current(), []);

  const choice = (key: "moveIn" | "moveWords" | "moveBg" | "moveHover", label: string, part: Part, options: [string, string][]) => (
    <Choice
      label={label}
      auto="None"
      options={options}
      value={options.some(([v]) => v === d[key]) ? d[key]! : ""}
      onChange={(v) => {
        if (v && v === d[key]) return play([part]);
        picked.current = v ? part : null;
        stop.current();
        set({ [key]: v || undefined });
      }}
    />
  );

  return (
    <Group title="Movement">
      {choice("moveIn", "As people scroll to it", "in", [
        ["fade", "Fade in"],
        ["up", "Slide up"],
        ["left", "From the left"],
        ["right", "From the right"],
        ["zoom", "Zoom in"],
        ["focus", "Soft focus"],
        ...(can.grid ? [["each", "One by one"] as [string, string]] : []),
      ])}
      {d.moveIn && <p className="text-xs text-ink-2">Whatever is already on the screen when your page opens is shown straight away. Older browsers show it without movement.</p>}
      {can.words && choice("moveWords", "Words, when the page opens", "words", [["rise", "Rise gently"]])}
      {onAPhoto(d, section.type, section.variant) && choice("moveBg", "Background photo", "back", [["zoom", "Slow zoom"], ["drift", "Drift while scrolling"]])}
      {can.hover &&
        choice("moveHover", can.grid ? "Mouse over a card, photo or button" : section.type === "hero" ? "Mouse over a photo or button" : "Mouse over a button", "hover", [
          ["lift", "Lift"],
          ["grow", "Grow"],
          ["glow", "Glow"],
        ])}
      {parts.length > 0 && (
        <>
          <Choice label="Speed" auto={null} options={[["calm", "Calm"], ["", "Normal"], ["quick", "Quick"]]} value={d.moveSpeed ?? ""} onChange={(v) => set({ moveSpeed: v || undefined })} />
          <button type="button" onClick={() => play(parts)} className="rounded-[3px] border border-guide bg-paper px-3 py-2 text-xs font-semibold text-guide hover:bg-guide-soft">
            <span aria-hidden="true">▶ </span>Play
          </button>
          {still && (
            <p role="status" className="text-xs text-ink-2">
              Your computer is set to reduce movement, so nothing plays here. Visitors with the same setting see the page still.
            </p>
          )}
        </>
      )}
    </Group>
  );
}
