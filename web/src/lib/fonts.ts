import { FONT_FILES, PAIR_VARS } from "@/lib/font-pairs";
import type { FontPairKey, Theme } from "@/lib/themes";

/**
 * Every font an owner can pick for headings and for body text ("Choose your own" in the theme
 * panel), and the site-wide text settings. All of it is optional: a theme with only `fonts` (a
 * pair) is drawn exactly as before.
 *
 * The pairs' ten fonts stay with next/font (lib/site-fonts.ts), whose CSS is on every page. The
 * others are plain files in public/fonts, and a page carries @font-face rules only for the ones
 * it uses (`fontFaces`), so adding a font here costs other pages nothing.
 *
 * Keys are mirrored in api/app/sections.py (FONTS, Theme).
 */
export const FONT_KEYS = [
  "fraunces",
  "playfair",
  "dmserif",
  "cormorant",
  "lora",
  "tiro",
  "inter",
  "dmsans",
  "manrope",
  "grotesk",
  "poppins",
  "hind",
  "karla",
  "nunito",
  "quicksand",
  "baloo2",
  "mukta",
  "oswald",
  "bebas",
  "anton",
  "caveat",
  "kalam",
] as const;
export type FontKey = (typeof FONT_KEYS)[number];

export const FONT_GROUPS = ["Classic", "Modern", "Friendly", "Bold", "Handwritten"] as const;

export type Font = {
  name: string;
  group: (typeof FONT_GROUPS)[number];
  /** Reads well as small text, so it is offered for the body too. */
  body?: boolean;
  /** Made with Hindi letters as well (a second file, fetched only by a page that has some). */
  hindi?: boolean;
  /** Headings are capitals unless the owner says otherwise. */
  uppercase?: boolean;
  /** One entry per file in public/fonts; "400 700" is one file with every weight between. None: a pair's font. */
  files?: string[];
};

export const FONTS: Record<FontKey, Font> = {
  fraunces: { name: "Fraunces", group: "Classic" },
  playfair: { name: "Playfair Display", group: "Classic" },
  dmserif: { name: "DM Serif Display", group: "Classic" },
  cormorant: { name: "Cormorant Garamond", group: "Classic" },
  lora: { name: "Lora", group: "Classic", body: true, files: ["400 700"] },
  tiro: { name: "Tiro Devanagari Hindi", group: "Classic", body: true, hindi: true, files: ["400"] },
  inter: { name: "Inter", group: "Modern", body: true },
  dmsans: { name: "DM Sans", group: "Modern", body: true },
  manrope: { name: "Manrope", group: "Modern", body: true },
  grotesk: { name: "Space Grotesk", group: "Modern" },
  poppins: { name: "Poppins", group: "Modern", body: true, hindi: true, files: ["400", "600", "700"] },
  hind: { name: "Hind", group: "Modern", body: true, hindi: true, files: ["400", "600", "700"] },
  karla: { name: "Karla", group: "Friendly", body: true },
  nunito: { name: "Nunito", group: "Friendly", body: true, files: ["400 800"] },
  quicksand: { name: "Quicksand", group: "Friendly", body: true, files: ["400 700"] },
  baloo2: { name: "Baloo 2", group: "Friendly", body: true, hindi: true, files: ["400 700"] },
  mukta: { name: "Mukta", group: "Friendly", body: true, hindi: true, files: ["400", "600", "700"] },
  oswald: { name: "Oswald", group: "Bold", uppercase: true },
  bebas: { name: "Bebas Neue", group: "Bold", files: ["400"] },
  anton: { name: "Anton", group: "Bold", files: ["400"] },
  caveat: { name: "Caveat", group: "Handwritten", files: ["400 700"] },
  kalam: { name: "Kalam", group: "Handwritten", body: true, hindi: true, files: ["400", "700"] },
};
export const BODY_FONT_KEYS = FONT_KEYS.filter((k) => FONTS[k].body);

/** The other site-wide text settings; no value is Auto. */
export const TEXT_CHOICES = {
  typeSize: ["small", "large"],
  headWeight: ["light", "bold"],
  headCase: ["typed", "capitals"],
  lineSpace: ["tight", "airy"],
} as const;

export type TextTheme = { headFont?: FontKey; bodyFont?: FontKey } & {
  [K in keyof typeof TEXT_CHOICES]?: (typeof TEXT_CHOICES)[K][number];
};
export type TextKey = keyof TextTheme;

/** Only the text settings that say something valid. */
export function normaliseText(theme: Partial<Record<string, unknown>> | undefined): TextTheme {
  const allowed: Record<TextKey, readonly string[]> = { headFont: FONT_KEYS, bodyFont: BODY_FONT_KEYS, ...TEXT_CHOICES };
  return Object.fromEntries(
    Object.entries(allowed).flatMap(([k, values]) => (values.includes(theme?.[k] as string) ? [[k, theme![k]]] : [])),
  );
}

const pairFont = (pair: FontPairKey, role: "head" | "body") => PAIR_VARS[pair][role].slice("--pcf-".length) as FontKey;

/** The two fonts a site is drawn in: the owner's own, or the pair's. */
export const usedFonts = (theme: Theme): { head: FontKey; body: FontKey } => ({
  head: theme.headFont ?? pairFont(theme.fonts, "head"),
  body: theme.bodyFont ?? pairFont(theme.fonts, "body"),
});

// --- weights ------------------------------------------------------------------------------------

/** Weight ranges the files hold: "500 700" is [500, 700], "400" is [400, 400]. */
function ranges(key: FontKey): [number, number][] {
  const files = FONTS[key].files ?? [FONT_FILES[`--pcf-${key}`].weight];
  return files.map((f) => f.split(" ").map(Number)).map(([lo, hi = lo]) => [lo, hi]);
}

/** Headings are 600 on Auto. These are what "Lighter" and "Bolder" mean, where the font has them. */
export function headWeights(key: FontKey): { light?: number; bold?: number } {
  const all = ranges(key);
  const [lo, hi] = [Math.min(...all.flat()), Math.max(...all.flat())];
  if (lo === hi) return {};
  // A font with nothing between regular and bold is already bold on Auto.
  const auto = all.some(([a, b]) => a <= 600 && b >= 600);
  return { ...(lo < 600 ? { light: lo } : {}), ...(auto && hi >= 700 ? { bold: 700 } : {}) };
}

function headWeight(theme: Theme): number | undefined {
  const { head } = usedFonts(theme);
  const chosen = theme.headWeight && headWeights(head)[theme.headWeight];
  if (chosen) return chosen;
  // One weight only: ask for that one, or the browser thickens it into a smudge.
  return FONTS[head].files?.length === 1 && FONTS[head].files[0] === "400" ? 400 : undefined;
}

// --- @font-face ---------------------------------------------------------------------------------

const LATIN = "U+0000-02FF,U+2000-200B,U+200E-206F,U+20AC,U+20B9,U+2122,U+2190-22FF";
const DEVANAGARI = "U+0900-097F,U+1CD0-1CF4,U+1CF7-1CF9,U+200C-200D,U+20A8,U+20F0,U+25CC,U+A830-A839,U+A8E0-A8FF,U+11B00-11B0A";

export type Face = { family: string; file: string; weight: string; range?: string };

/** The faces a theme needs from public/fonts: none for a site on a pair. */
export function fontFaces(theme: Theme): Face[] {
  const { head, body } = usedFonts(theme);
  const need = new Map<FontKey, number[]>();
  const add = (key: FontKey, weights: number[]) => need.set(key, [...(need.get(key) ?? []), ...weights]);
  add(head, [headWeight(theme) ?? 600]);
  add(body, [400, 600]);
  return [...need].flatMap(([key, weights]) => {
    const { files, hindi } = FONTS[key];
    if (!files) return [];
    const gap = (file: string, w: number) => {
      const [lo, hi = lo] = file.split(" ").map(Number);
      return w < lo ? lo - w : w > hi ? w - hi : 0;
    };
    // The file for each weight; a tie goes to the heavier one, as the browser would.
    const used = new Set(weights.map((w) => files.reduce((a, b) => (gap(b, w) <= gap(a, w) ? b : a))));
    return files
      .filter((f) => used.has(f))
      .flatMap((weight) => {
        const file = `${key}-${weight.replace(" ", "-")}`;
        const face = { family: `pc-${key}`, weight };
        return hindi
          ? [
              { ...face, file: `${file}-devanagari.woff2`, range: DEVANAGARI },
              { ...face, file: `${file}.woff2`, range: LATIN },
            ]
          : [{ ...face, file: `${file}.woff2` }];
      });
  });
}

/** `base` is where the files are: "/fonts/" on the web, "fonts/" in an export. */
export const faceCss = (faces: Face[], base: string) =>
  faces
    .map(
      (f) =>
        `@font-face{font-family:${f.family};src:url(${base}${f.file}) format("woff2");font-weight:${f.weight};font-display:swap${f.range ? `;unicode-range:${f.range}` : ""}}`,
    )
    .join("\n");

/** A picker row's name in its own font: a 1–5 KB file holding only the letters of that name. */
export const previewCss = (keys: readonly FontKey[]) =>
  keys.map((k) => `@font-face{font-family:pcv-${k};src:url(/fonts/preview/${k}.woff2) format("woff2");font-display:swap}`).join("\n");

// --- drawing it ---------------------------------------------------------------------------------

function family(key: FontKey): string {
  const { group, files } = FONTS[key];
  const rest = group === "Classic" ? "Georgia, serif" : group === "Handwritten" ? "cursive" : "system-ui, sans-serif";
  return `${files ? `pc-${key}` : `var(--pcf-${key})`}, ${rest}`;
}

const SIZES = { small: { head: 0.9, text: 0.92 }, large: { head: 1.1, text: 1.12 } };
const LINES = { tight: { head: 0.95, text: 0.9 }, airy: { head: 1.1, text: 1.15 } };
/** Hindi has marks above and below its letters, which touch at a Latin heading's spacing. */
const HINDI_LINES = 1.14;

/** The variables behind an owner's own fonts and text settings; nothing for a site on Auto. */
export function textVars(theme: Theme): Record<string, string> {
  const { head } = usedFonts(theme);
  const v: Record<string, string> = {};
  if (theme.headFont) {
    v["--pc-font-head"] = family(theme.headFont);
    v["--pc-head-transform"] = FONTS[head].uppercase ? "uppercase" : "none";
  }
  if (theme.bodyFont) v["--pc-font-body"] = family(theme.bodyFont);
  if (theme.headCase) v["--pc-head-transform"] = theme.headCase === "capitals" ? "uppercase" : "none";
  const weight = headWeight(theme);
  if (weight) v["--pc-hw"] = String(weight);
  if (theme.typeSize) {
    const s = SIZES[theme.typeSize];
    // --pc-hs and --pc-ts are what sizes multiply by; a section with its own multiplies these.
    v["--pc-hs"] = v["--pc-size-head"] = String(s.head);
    v["--pc-ts"] = v["--pc-size-text"] = String(s.text);
  }
  const lines = theme.lineSpace && LINES[theme.lineSpace];
  const hindi = FONTS[head].hindi ? HINDI_LINES : 1;
  if (lines || hindi > 1) {
    v["--pc-lh"] = String(lines ? lines.text : 1);
    v["--pc-lh-head"] = String(Math.round((lines ? lines.head : 1) * hindi * 1000) / 1000);
  }
  return v;
}

/** `data-text` on the site root: which rules in site.css ("the whole site's text") apply. */
export function textTokens(theme: Theme): string | undefined {
  const v = textVars(theme);
  const on = [
    (theme.headFont || theme.bodyFont) && "own",
    v["--pc-hw"] && "weight",
    v["--pc-hs"] && "size",
    v["--pc-lh"] && "lines",
  ].filter(Boolean);
  return on.length ? on.join(" ") : undefined;
}
