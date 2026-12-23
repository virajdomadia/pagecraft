"use client";

import { useState } from "react";
import { isColour } from "@/lib/themes";

/**
 * One colour: the browser's own picker beside a box for typing or pasting a code. With
 * `onAuto` it can also be left to the theme; `value` is then "" and `shown` is what that gives.
 */
export function ColourInput({
  label,
  hint,
  value,
  shown,
  onChange,
  onAuto,
}: {
  label: string;
  hint?: string;
  value: string;
  shown?: string;
  onChange: (hex: string) => void;
  onAuto?: () => void;
}) {
  // What is being typed, until it is a whole colour: "#2F" must not reach the site.
  const [typed, setTyped] = useState<string | null>(null);
  const pick = (v: string) => {
    const hex = v.startsWith("#") ? v : `#${v}`;
    if (isColour(hex)) {
      setTyped(null);
      onChange(hex.toLowerCase());
    } else setTyped(v);
  };
  return (
    <div className="flex items-end gap-2">
      <input
        type="color"
        aria-label={label}
        value={isColour(value) ? value : (shown ?? "#ffffff")}
        onChange={(e) => pick(e.target.value)}
        className="h-9 w-11 shrink-0 cursor-pointer rounded-[3px] border border-line bg-paper p-0.5"
      />
      <label className="min-w-0 flex-1">
        <span className="block text-xs font-semibold">
          {label} {hint && <span className="font-normal text-ink-2">· {hint}</span>}
        </span>
        <input
          className="mt-0.5 block w-full rounded-[3px] border border-line bg-paper px-2 py-1 font-mono text-[13px] outline-none focus:border-guide"
          value={typed ?? value}
          placeholder={onAuto ? "Auto" : undefined}
          maxLength={7}
          spellCheck={false}
          onChange={(e) => pick(e.target.value.trim())}
          onBlur={() => setTyped(null)}
        />
      </label>
      {onAuto && value && (
        <button type="button" onClick={onAuto} aria-label={`${label}: back to Auto`} className="h-[30px] shrink-0 rounded-[3px] px-1.5 text-xs font-semibold text-guide hover:bg-guide-soft">
          Auto
        </button>
      )}
    </div>
  );
}
