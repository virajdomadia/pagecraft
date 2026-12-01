import type { FontPairKey } from "@/lib/themes";

/* The pairs' CSS variables, kept apart from next/font (lib/site-fonts.ts), which only works in
 * pages: the static export route (app/api/export) needs these too. */
export const PAIR_VARS: Record<FontPairKey, { head: string; body: string }> = {
  "fraunces-inter": { head: "--pcf-fraunces", body: "--pcf-inter" },
  "playfair-karla": { head: "--pcf-playfair", body: "--pcf-karla" },
  "dmserif-dmsans": { head: "--pcf-dmserif", body: "--pcf-dmsans" },
  "oswald-inter": { head: "--pcf-oswald", body: "--pcf-inter" },
  "spacegrotesk-inter": { head: "--pcf-grotesk", body: "--pcf-inter" },
  "cormorant-manrope": { head: "--pcf-cormorant", body: "--pcf-manrope" },
};

export function fontVars(pair: FontPairKey): Record<string, string> {
  const v = PAIR_VARS[pair];
  return {
    "--pc-font-head": `var(${v.head}), Georgia, serif`,
    "--pc-font-body": `var(${v.body}), system-ui, sans-serif`,
  };
}

/** The static export (D3) ships a pair's two faces as files: variable → file in src/assets/fonts. */
export const FONT_FILES: Record<string, { file: string; weight: string }> = {
  "--pcf-fraunces": { file: "fraunces-600-700.woff2", weight: "600 700" },
  "--pcf-inter": { file: "inter-400-600.woff2", weight: "400 600" },
  "--pcf-playfair": { file: "playfair-600-700.woff2", weight: "600 700" },
  "--pcf-karla": { file: "karla-400-600.woff2", weight: "400 600" },
  "--pcf-dmserif": { file: "dmserif-400.woff2", weight: "400" },
  "--pcf-dmsans": { file: "dmsans-400-600.woff2", weight: "400 600" },
  "--pcf-oswald": { file: "oswald-500-600.woff2", weight: "500 600" },
  "--pcf-grotesk": { file: "grotesk-500-700.woff2", weight: "500 700" },
  "--pcf-cormorant": { file: "cormorant-500-600.woff2", weight: "500 600" },
  "--pcf-manrope": { file: "manrope-400-800.woff2", weight: "400 800" },
};

export function pairVars(pair: FontPairKey): string[] {
  return [PAIR_VARS[pair].head, PAIR_VARS[pair].body];
}
