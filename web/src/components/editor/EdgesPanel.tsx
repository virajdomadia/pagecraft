"use client";

import { ColourInput } from "@/components/editor/ColourInput";
import { Choice, Group, type Near, type SetDesign, Slider } from "@/components/editor/DesignPanel";
import type { Palette } from "@/lib/themes";
import type { SectionJson } from "@/lib/doc/model";
import { type Design, DESIGN_RANGES, hasCards } from "@/sections/design";
import { EDGE_LABELS, edgeSides, FLIPS, paintOf } from "@/sections/edges";

const SIZES: [string, string][] = [["small", "Small"], ["medium", "Medium"], ["large", "Large"]];
const LINES: [string, string][] = [["thin", "Thin"], ["thick", "Thick"]];

/** The Design tab's "Edges" and "Cards": where this section meets its neighbours, and its boxes. */
export function EdgesPanel({ section, palette: p, near = {}, set }: { section: SectionJson; palette: Palette; near?: Near; set: SetDesign }) {
  const d = (section.props.design ?? {}) as Design;
  const can = edgeSides(section.type);
  const slant = section.type === "banner" && section.variant === "slant";
  // A menu and a footer come with a thin line, so there "None" means something.
  const lines = section.type === "nav" || section.type === "footer" ? ([["none", "None"], ...LINES] as [string, string][]) : LINES;
  const mine = paintOf(section, p);

  const side = (name: "Top" | "Bottom") => {
    const top = name === "Top";
    const shape = top ? d.edgeTop : d.edgeBottom;
    const other = top ? near.above : near.below;
    const taken = top && other && edgeSides(other.type).bottom && (other.props.design as Design | undefined)?.edgeBottom;
    const same = mine !== null && mine === (other ? paintOf(other, p) : p.bg.toLowerCase());
    const where = top ? "above" : "below";
    return (
      <>
        <Choice label={`${name} edge`} auto="Straight" options={EDGE_LABELS} value={shape ?? ""} onChange={(v) => set({ [`edge${name}`]: v || undefined })} />
        {shape && (
          <>
            {taken ? (
              <Hint>The section above already has a shaped bottom edge, so that one shows here.</Hint>
            ) : (
              same && (
                <Hint>
                  {other
                    ? `The section ${where} has the same background, so this edge won't show. Give one of them another background.`
                    : `There is no section ${where}, and the page there has the same colour, so this edge won't show. Give this section another background.`}
                </Hint>
              )
            )}
            <Choice label={`${name} edge size`} auto={null} options={SIZES} value={(top ? d.edgeTopSize : d.edgeBottomSize) || "medium"} onChange={(v) => set({ [`edge${name}Size`]: v === "medium" ? undefined : v })} />
            {FLIPS.has(shape) && (
              <label className="flex items-center gap-2 text-[13px]">
                <input
                  type="checkbox"
                  checked={Boolean(top ? d.edgeTopFlip : d.edgeBottomFlip)}
                  onChange={(e) => set({ [`edge${name}Flip`]: e.target.checked || undefined })}
                  className="h-4 w-4 accent-[#4338CA]"
                />
                Turn the {name.toLowerCase()} edge the other way
              </label>
            )}
          </>
        )}
        {!shape && !slant && <Choice label={`Line at the ${name.toLowerCase()}`} options={lines} value={(top ? d.lineTop : d.lineBottom) ?? ""} onChange={(v) => set({ [`line${name}`]: v || undefined })} />}
      </>
    );
  };
  const lined = (l?: string) => l === "thin" || l === "thick";

  return (
    <>
      <Group title="Edges">
        {can.top && side("Top")}
        {can.bottom && side("Bottom")}
        {!slant && ((can.top && !d.edgeTop && lined(d.lineTop)) || (can.bottom && !d.edgeBottom && lined(d.lineBottom))) && (
          <ColourInput label="Line colour" value={d.lineColour ?? ""} shown={p.line} onChange={(v) => set({ lineColour: v })} onAuto={() => set({ lineColour: undefined })} />
        )}
      </Group>
      {hasCards(section.type, section.variant) && (
        <Group title="Cards">
          <Choice label="Border" options={[["none", "None"], ...LINES]} value={d.cardBorder ?? ""} onChange={(v) => set({ cardBorder: v || undefined })} />
          <Choice label="Shadow" options={[["none", "None"], ["soft", "Soft"], ["strong", "Strong"]]} value={d.cardShadow ?? ""} onChange={(v) => set({ cardShadow: v || undefined })} />
          <Slider label="Round corners" unit=" px" step={2} range={DESIGN_RANGES.cardRadius} start={12} value={d.cardRadius ?? null} onChange={(v) => set({ cardRadius: v ?? undefined })} />
        </Group>
      )}
    </>
  );
}

const Hint = ({ children }: { children: React.ReactNode }) => (
  <p role="status" className="rounded-[3px] border border-line bg-paper px-2.5 py-2 text-xs text-ink-2">
    {children}
  </p>
);
