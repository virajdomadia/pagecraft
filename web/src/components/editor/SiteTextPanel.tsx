"use client";

import { useId, useState } from "react";
import { Choice } from "@/components/editor/DesignPanel";
import type { ThemeKey } from "@/lib/doc/ops";
import { BODY_FONT_KEYS, FONT_GROUPS, FONT_KEYS, type FontKey, FONTS, headWeights, previewCss, usedFonts } from "@/lib/fonts";
import type { Theme } from "@/lib/themes";

const lbl = "font-mono text-xs font-medium uppercase tracking-[0.08em] text-muted";

/** Theme panel, under the font pairs: the two fonts picked one by one, and the whole site's text settings. */
export function SiteTextPanel({ theme, onChange }: { theme: Theme; onChange: (values: Partial<Record<ThemeKey, string>>) => void }) {
  const own = !!(theme.headFont || theme.bodyFont);
  const [open, setOpen] = useState(own);
  const { head, body } = usedFonts(theme);
  const weights = headWeights(head);
  const capitals = FONTS[head].uppercase ? "capitals" : "typed";
  return (
    <>
      <div className="-mt-4">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className={`flex w-full items-center gap-3 rounded-[3px] border px-2.5 py-2.5 text-left text-xs font-semibold transition ${own ? "border-guide bg-guide-soft" : "border-line bg-paper hover:border-guide/60"}`}
        >
          <span className="w-9 text-[22px] leading-none" aria-hidden="true">
            Aa
          </span>
          <span className="flex-1">Choose your own fonts</span>
          <span aria-hidden="true" className={`text-muted transition ${open ? "rotate-180" : ""}`}>
            ⌄
          </span>
        </button>
        {open && (
          <div className="mt-2 grid gap-3 rounded-[3px] border border-line bg-desk/60 p-2.5">
            <FontPicker label="Headings" keys={FONT_KEYS} value={head} onChange={(headFont) => onChange({ headFont })} />
            <FontPicker label="Everything else" keys={BODY_FONT_KEYS} value={body} onChange={(bodyFont) => onChange({ bodyFont })} />
          </div>
        )}
      </div>

      <fieldset className="grid min-w-0 gap-4">
        <legend className={`${lbl} mb-2`}>Text on the whole site</legend>
        <Choice
          label="Size"
          auto={null}
          options={[
            ["small", "Small"],
            ["", "Normal"],
            ["large", "Large"],
          ]}
          value={theme.typeSize ?? ""}
          onChange={(typeSize) => onChange({ typeSize })}
        />
        {(weights.light || weights.bold) && (
          <Choice
            label="Heading thickness"
            auto={null}
            options={[...(weights.light ? [["light", "Thinner"] as [string, string]] : []), ["", "Normal"], ...(weights.bold ? [["bold", "Thicker"] as [string, string]] : [])]}
            value={theme.headWeight && weights[theme.headWeight] ? theme.headWeight : ""}
            onChange={(headWeight) => onChange({ headWeight })}
          />
        )}
        <Choice
          label="Heading letters"
          auto={null}
          options={[
            ["typed", "As typed"],
            ["capitals", "ALL CAPITALS"],
          ]}
          value={theme.headCase ?? capitals}
          onChange={(v) => onChange({ headCase: v === capitals ? "" : v })}
        />
        <Choice
          label="Space between lines"
          auto={null}
          options={[
            ["tight", "Less"],
            ["", "Normal"],
            ["airy", "More"],
          ]}
          value={theme.lineSpace ?? ""}
          onChange={(lineSpace) => onChange({ lineSpace })}
        />
      </fieldset>
    </>
  );
}

function FontPicker({ label, keys, value, onChange }: { label: string; keys: readonly FontKey[]; value: FontKey; onChange: (key: FontKey) => void }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  return (
    <div>
      {/* The names' own small files, asked for only once they are on screen. */}
      <style>{previewCss(open ? keys : [value])}</style>
      <p id={`${id}-l`} className="text-xs font-semibold">
        {label}
      </p>
      <button
        type="button"
        aria-expanded={open}
        aria-labelledby={`${id}-l ${id}-v`}
        onClick={() => setOpen(!open)}
        className="mt-1 flex min-h-10 w-full items-center justify-between gap-2 rounded-[3px] border border-line bg-paper px-2.5 text-left hover:border-guide/60"
      >
        <span id={`${id}-v`} className="truncate text-[17px]" style={{ fontFamily: `pcv-${value}, system-ui` }}>
          {FONTS[value].name}
        </span>
        <span aria-hidden="true" className="text-xs font-medium text-guide">
          {open ? "Done" : "Change"}
        </span>
      </button>
      {open && (
        <div role="radiogroup" aria-labelledby={`${id}-l`} className="mt-1 max-h-72 overflow-y-auto rounded-[3px] border border-line bg-paper p-1">
          {FONT_GROUPS.map((group) => {
            const inGroup = keys.filter((k) => FONTS[k].group === group);
            return (
              inGroup.length > 0 && (
                <div key={group}>
                  <p className="px-1.5 pb-0.5 pt-2 text-[11px] font-semibold text-muted">{group}</p>
                  {inGroup.map((k) => (
                    <label
                      key={k}
                      className={`relative flex min-h-9 cursor-pointer items-center justify-between gap-2 rounded-[3px] px-1.5 has-focus-visible:outline-2 has-focus-visible:outline-guide ${k === value ? "bg-guide-soft" : "hover:bg-desk"}`}
                    >
                      <input type="radio" name={id} aria-label={`${FONTS[k].name}${FONTS[k].hindi ? ", has Hindi letters" : ""}`} checked={k === value} onChange={() => onChange(k)} className="absolute opacity-0" />
                      <span className="truncate text-[17px]" style={{ fontFamily: `pcv-${k}, system-ui` }}>
                        {FONTS[k].name}
                      </span>
                      {FONTS[k].hindi && (
                        <span lang="hi" className="shrink-0 text-[15px] text-ink-2" style={{ fontFamily: `pcv-${k}, system-ui` }}>
                          हिंदी
                        </span>
                      )}
                    </label>
                  ))}
                </div>
              )
            );
          })}
        </div>
      )}
      {open && <p className="mt-1.5 text-xs text-ink-2">Writing in Hindi? Fonts marked हिंदी have Hindi letters that match.</p>}
    </div>
  );
}
