import type { CSSProperties } from "react";
import { z } from "zod";
import { contrast, groundPalette, isColour, mix, textOn } from "@/lib/themes";
import type { SectionType } from "@/sections/types";

/**
 * What an owner can change about how one section looks. Everything is optional and starts on
 * Auto: a section with no `design` is drawn exactly as its layout and the site's theme say.
 * Mirrored by `Design` in api/app/sections.py (the catalog test compares the two).
 */

const FOCUS = ["center", "top", "bottom", "left", "right"] as const;

/** Where one section meets the next (sections/edges.ts). */
const EDGES = ["wave", "curve", "slant", "zigzag", "torn", "scallops", "rounded"] as const;

/** `""` is Auto. */
export const DESIGN_CHOICES = {
  bg: ["colour", "fade", "photo"],
  bgDirection: ["down", "right", "diagonal"],
  bgTint: ["dark", "light"],
  bgFocus: FOCUS,
  align: ["left", "center", "right"],
  photoShape: ["natural", "wide", "standard", "square", "tall", "circle"],
  photoFocus: FOCUS,
  btnStyle: ["filled", "outline", "link"],
  btnShape: ["square", "soft", "pill"],
  btnSize: ["small", "medium", "large"],
  edgeTop: EDGES,
  edgeTopSize: ["small", "medium", "large"],
  edgeBottom: EDGES,
  edgeBottomSize: ["small", "medium", "large"],
  lineTop: ["none", "thin", "thick"],
  lineBottom: ["none", "thin", "thick"],
  cardBorder: ["none", "thin", "thick"],
  cardShadow: ["none", "soft", "strong"],
  moveIn: ["fade", "up", "left", "right", "zoom", "focus", "each"],
  moveWords: ["rise"],
  moveBg: ["zoom", "drift"],
  moveHover: ["lift", "grow", "glow"],
  moveSpeed: ["calm", "quick"],
} as const;
export const DESIGN_COLOURS = ["bgColour", "bgColour2", "headColour", "textColour", "cardColour", "btnColour", "lineColour"] as const;
/** [least, most]; pixels, percent, or a share of the screen's height. */
export const DESIGN_RANGES = {
  bgShade: [0, 90],
  headSize: [60, 200],
  textSize: [80, 150],
  padTop: [0, 240],
  padBottom: [0, 240],
  height: [0, 100],
  width: [480, 1600],
  gap: [0, 96],
  cols: [1, 6],
  colsPhone: [1, 3],
  photoRadius: [0, 80],
  cardRadius: [0, 40],
} as const;
export const DESIGN_FLAGS = [
  "hideKicker",
  "hideHeading",
  "hideText",
  "hideButtons",
  "hidePhotos",
  "hideIcons",
  "hidePrices",
  "hideCaptions",
  "hidePhone",
  "hideDesktop",
  "edgeTopFlip",
  "edgeBottomFlip",
] as const;

type ChoiceKey = keyof typeof DESIGN_CHOICES;
type ColourKey = (typeof DESIGN_COLOURS)[number];
type RangeKey = keyof typeof DESIGN_RANGES;
type FlagKey = (typeof DESIGN_FLAGS)[number];
export type Design = { [K in ChoiceKey]?: string } & { [K in ColourKey]?: string } & { [K in RangeKey]?: number | null } & {
  [K in FlagKey]?: boolean;
} & { bgPhoto?: { url: string } };
export type DesignKey = keyof Design;

export const designSchema = (imageUrl: z.ZodTypeAny) =>
  z
    .object({
      ...Object.fromEntries(Object.entries(DESIGN_CHOICES).map(([k, v]) => [k, z.enum(["", ...v]).optional()])),
      ...Object.fromEntries(DESIGN_COLOURS.map((k) => [k, z.string().refine((v) => v === "" || isColour(v), "Colours look like #2F5D45").optional()])),
      ...Object.fromEntries(Object.entries(DESIGN_RANGES).map(([k, [lo, hi]]) => [k, z.number().int().min(lo).max(hi).nullable().optional()])),
      ...Object.fromEntries(DESIGN_FLAGS.map((k) => [k, z.boolean().optional()])),
      bgPhoto: z.object({ url: imageUrl }).strict().optional(),
    })
    .strict()
    .optional();

export const designSummary = () => ({
  kind: "object",
  fields: {
    ...Object.fromEntries(Object.entries(DESIGN_CHOICES).map(([k, v]) => [k, { kind: "enum", values: ["", ...v] }])),
    ...Object.fromEntries(DESIGN_COLOURS.map((k) => [k, { kind: "text", max: null }])),
    ...Object.fromEntries(Object.entries(DESIGN_RANGES).map(([k, [min, max]]) => [k, { kind: "number", min, max }])),
    ...Object.fromEntries(DESIGN_FLAGS.map((k) => [k, { kind: "bool" }])),
    bgPhoto: { kind: "object", fields: { url: { kind: "text", max: 300 } } },
  },
});

// --- what makes sense where ---------------------------------------------------------------------

/** Words sit on the section's own photo there, so a background behind it would never be seen. */
const ON_A_PHOTO = new Set(["hero/full", "banner/center", "banner/left", "banner/bottom", "banner/frame", "banner/slant"]);
export const takesBackground = (type: string, variant: string) => !ON_A_PHOTO.has(`${type}/${variant}`);

/** The section is filled by a photo, its layout's or the owner's: something for `moveBg` to move. */
export const onAPhoto = (d: Design, type: string, variant: string) =>
  !takesBackground(type, variant) || ["hero/panel", "hero/panel-center", "banner/box"].includes(`${type}/${variant}`) || (d.bg === "photo" && Boolean(d.bgPhoto?.url));

const GRIDS = new Set(["features", "gallery", "testimonials", "pricing", "faq", "contact"]);
const PHOTOS = new Set(["hero", "gallery", "contact", "banner"]);
const BUTTONS = new Set(["nav", "hero", "pricing", "contact", "banner", "cta"]);
export const HIDEABLE: Record<SectionType, FlagKey[]> = {
  nav: ["hideButtons"],
  hero: ["hideKicker", "hideText", "hideButtons", "hidePhotos"],
  features: ["hideKicker", "hideHeading", "hideText", "hideIcons", "hidePrices"],
  gallery: ["hideKicker", "hideHeading", "hideCaptions"],
  testimonials: ["hideKicker", "hideHeading"],
  pricing: ["hideKicker", "hideHeading", "hideText", "hideButtons"],
  faq: ["hideKicker", "hideHeading"],
  contact: ["hideKicker", "hideHeading", "hideText", "hideIcons", "hideButtons", "hidePhotos"],
  banner: ["hideKicker", "hideText", "hideButtons"],
  cta: ["hideText", "hideButtons"],
  footer: ["hideText"],
};
/** Layouts with boxes of their own, which a border, a shadow and rounder corners suit. */
const CARDS = new Set([
  "nav/pill",
  ...["panel", "panel-center", "overlap", "framed"].map((v) => `hero/${v}`),
  ...["grid-3", "grid-2", "filled"].map((v) => `features/${v}`),
  ...["cards", "strip", "two", "spotlight", "bubbles"].map((v) => `testimonials/${v}`),
  ...["cards", "table", "centered", "filled"].map((v) => `pricing/${v}`),
  "faq/cards",
  "faq/boxes",
  "contact/boxes",
  "contact/form-side",
  "banner/box",
  ...["card", "filled", "outline"].map((v) => `cta/${v}`),
]);
export const hasCards = (type: string, variant: string) => CARDS.has(`${type}/${variant}`);

export const offers = (type: string) => ({
  align: type !== "nav",
  height: type !== "nav" && type !== "footer",
  grid: GRIDS.has(type),
  photos: PHOTOS.has(type),
  photoShape: PHOTOS.has(type) && type !== "banner",
  buttons: BUTTONS.has(type),
  words: type === "hero" || type === "banner",
  hover: GRIDS.has(type) || PHOTOS.has(type) || BUTTONS.has(type),
});

// --- drawing it ---------------------------------------------------------------------------------

export const DEFAULT_SHADE = 55;
const RATIO: Record<string, string> = { natural: "auto", wide: "16 / 9", standard: "4 / 3", square: "1 / 1", tall: "3 / 4", circle: "1 / 1" };
const ANGLE: Record<string, string> = { down: "180deg", right: "90deg", diagonal: "135deg" };
const LINE: Record<string, string> = { none: "0px", thin: "1px", thick: "4px" };
/** Scroll the section's entrance takes, the same for one item, a hover, and one slow zoom. */
const SPEED: Record<string, [string, string, string, string]> = { calm: ["70svh", "65%", "420ms", "28s"], quick: ["30svh", "35%", "140ms", "9s"] };
const colour = (v: unknown) => (isColour(v) ? v : undefined);

/** The colours words sit on, for the readability hint; undefined when it's the theme's own. */
export function ground(d: Design): string[] | undefined {
  if (d.bg === "colour" && colour(d.bgColour)) return [d.bgColour!];
  if (d.bg === "fade" && colour(d.bgColour) && colour(d.bgColour2)) return [d.bgColour!, d.bgColour2!];
  if (d.bg === "photo" && d.bgPhoto?.url) {
    // The hardest case the photo could be: white under a dark tint, black under a light one.
    const t = (d.bgShade ?? DEFAULT_SHADE) / 100;
    return [d.bgTint === "light" ? mix("#000000", "#ffffff", t) : mix("#ffffff", "#000000", t)];
  }
  return undefined;
}

export type Drawn = {
  /** Which rules in site.css ("a section's own design") apply. */
  tokens?: string;
  style?: CSSProperties;
  photo?: { url: string; focus: string; shade: string };
  /** The section has its own background, so the Page / Tint / Accent setting steps aside. */
  ownGround: boolean;
};

export function drawDesign(design: Design | undefined, type: string, variant: string): Drawn {
  if (!design) return { ownGround: false };
  const on: string[] = [];
  const v: Record<string, string> = {};
  const drawn: Drawn = { ownGround: false };
  const apply = (token: string, name?: string, value?: string | number) => {
    if (!on.includes(token)) on.push(token);
    if (name) v[name] = String(value);
  };

  const bases = takesBackground(type, variant) ? ground(design) : undefined;
  if (bases) {
    const photo = design.bg === "photo";
    const light = design.bgTint === "light";
    const p = photo ? groundPalette([light ? "#ffffff" : "#111111"]) : groundPalette(bases);
    Object.assign(v, {
      "--pc-bg": p.bg,
      "--pc-surface": p.surface,
      "--pc-ink": p.ink,
      "--pc-muted": photo ? p.ink : p.muted,
      "--pc-line": photo ? `${p.ink}66` : p.line,
      "--pc-accent-text": p.ink,
      color: p.ink,
      background: bases.length === 2 ? `linear-gradient(${ANGLE[design.bgDirection || "down"]}, ${bases[0]}, ${bases[1]})` : photo ? p.bg : bases[0],
    });
    apply("bg");
    drawn.ownGround = true;
    if (photo)
      drawn.photo = {
        url: design.bgPhoto!.url,
        focus: design.bgFocus || "center",
        shade: `rgb(${light ? "255 255 255" : "0 0 0"} / ${(design.bgShade ?? DEFAULT_SHADE) / 100})`,
      };
  }

  if (colour(design.headColour)) apply("head", "--d-head", design.headColour);
  if (colour(design.textColour)) apply("text", "--d-text", design.textColour);
  if (colour(design.cardColour)) {
    const p = groundPalette([design.cardColour!]);
    apply("card", "--d-card", design.cardColour);
    v["--d-card-ink"] = colour(design.textColour) ?? p.ink;
    v["--d-card-muted"] = colour(design.textColour) ?? p.muted;
  }
  if (design.headSize) v["--pc-hs"] = `calc(${design.headSize / 100} * var(--pc-size-head, 1))`;
  if (design.textSize) apply("size", "--pc-ts", `calc(${design.textSize / 100} * var(--pc-size-text, 1))`);

  const can = offers(type);
  if (can.align && design.align) {
    const j = { left: "start", center: "center", right: "end" }[design.align] ?? "start";
    apply("align", "--d-align", j);
    v["--d-ml"] = design.align === "left" ? "0" : "auto";
    v["--d-mr"] = design.align === "right" ? "0" : "auto";
  }
  if (design.padTop != null) apply("top", "--d-top", `${design.padTop}px`);
  if (design.padBottom != null) apply("bottom", "--d-bottom", `${design.padBottom}px`);
  if (can.height && design.height) apply("height", "--d-height", `${design.height}svh`);
  if (design.width) apply("width", "--d-width", `${design.width}px`);
  if (can.grid) {
    if (design.gap != null) apply("gap", "--d-gap", `${design.gap}px`);
    if (design.cols) apply("cols", "--d-cols", design.cols);
    if (design.cols && design.cols > 1) apply("cols-many");
    if (design.colsPhone) apply("cols-phone", "--d-cols-phone", design.colsPhone);
    if (design.colsPhone && design.colsPhone > 1) apply("cols-phone-many");
  }
  if (can.photos) {
    if (can.photoShape && design.photoShape) apply("shape", "--d-ratio", RATIO[design.photoShape] ?? "auto");
    if (can.photoShape && (design.photoShape === "circle" || design.photoRadius != null))
      apply("radius", "--d-radius", design.photoShape === "circle" ? "50%" : `${design.photoRadius}px`);
    if (design.photoFocus) apply("focus", "--d-focus", design.photoFocus);
  }
  if (can.buttons) {
    const c = colour(design.btnColour);
    const style = design.btnStyle || (c ? "filled" : "");
    if (style) {
      apply(`btn-${style}`);
      v["--d-btn"] = c ?? (style === "filled" ? "var(--pc-accent)" : "currentColor");
      v["--d-btn-ink"] = c ? textOn(c) : "var(--pc-accent-ink)";
    }
    if (design.btnShape) apply("btn-shape", "--d-btn-radius", { square: "0px", soft: "10px", pill: "999px" }[design.btnShape] ?? "10px");
    if (design.btnSize) apply(`btn-${design.btnSize}`);
  }
  if (type !== "nav" && design.lineTop) apply("line-top", "--d-line-top", LINE[design.lineTop] ?? "0px");
  if (type !== "footer" && design.lineBottom) apply("line-bottom", "--d-line-bottom", LINE[design.lineBottom] ?? "0px");
  if (colour(design.lineColour)) apply("line-colour", "--d-line", design.lineColour);
  if (hasCards(type, variant)) {
    if (design.cardBorder) apply("card-border", "--d-card-border", { none: "0px", thin: "1px", thick: "3px" }[design.cardBorder] ?? "0px");
    if (design.cardShadow) apply(`card-shadow-${design.cardShadow}`);
    if (design.cardRadius != null) apply("card-radius", "--d-card-radius", `${design.cardRadius}px`);
  }
  const moves = [
    design.moveIn && (design.moveIn !== "each" || can.grid) && (design.moveIn === "each" ? "in-each" : "in"),
    can.words && design.moveWords && `words-${design.moveWords}`,
    design.moveBg && onAPhoto(design, type, variant) && `back-${design.moveBg}`,
    can.hover && design.moveHover && `hover hover-${design.moveHover}`,
  ].filter((m): m is string => Boolean(m));
  if (moves.length) {
    moves.forEach((m) => apply(m));
    if (moves.includes("in")) v["--d-in"] = `pc-in-${design.moveIn}`;
    const speed = SPEED[design.moveSpeed ?? ""];
    if (speed) ["--d-span", "--d-each", "--d-quick", "--d-slow"].forEach((name, i) => (v[name] = speed[i]));
  }
  for (const flag of DESIGN_FLAGS)
    if (design[flag] && (flag === "hidePhone" || flag === "hideDesktop" || HIDEABLE[type as SectionType]?.includes(flag))) apply(flag);

  if (on.length) drawn.tokens = on.join(" ");
  if (Object.keys(v).length) drawn.style = v as CSSProperties;
  return drawn;
}

/** The worst contrast between a text colour and what it sits on. */
export const reads = (text: string, on: string[]) => Math.min(...on.map((c) => contrast(text, c)));
