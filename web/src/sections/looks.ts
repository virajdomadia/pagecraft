import { z } from "zod";
import type { Json, SectionJson } from "@/lib/doc/model";
import { contrast, luminance, mix, type Palette, textOn } from "@/lib/themes";
import { type Design, DESIGN_CHOICES, DESIGN_FLAGS, designSchema, designSummary, ground, offers, reads, takesBackground } from "@/sections/design";
import { ID_RE, imageUrlSchema, TONES } from "@/sections/fields";

/**
 * Whole looks for a section: the ready-made ones, worked out from the site's own colours, and the
 * styles an owner saves (`site.styles`). Using one copies its settings onto the section. Written
 * against whatever settings `Design` has, so a new one is saved and used without a change here.
 */

/** `tone` is the section's Page / Tint / Accent; it only shows while the design has no background. */
export type Look = { tone?: string; design: Design };

export const MAX_STYLES = 12;
export const MAX_STYLE_NAME = 40;
const TONE_KEYS = TONES.map((t) => t.value) as [string, ...string[]];

/** Mirrored by `SavedStyle` in api/app/sections.py. */
export const styleSchema = z
  .object({
    id: z.string().regex(ID_RE),
    name: z.string().max(MAX_STYLE_NAME),
    tone: z.enum(TONE_KEYS).optional(),
    design: designSchema(imageUrlSchema).unwrap(),
  })
  .strict();
export const styleSummary = () => ({
  id: { kind: "text", max: null },
  name: { kind: "text", max: MAX_STYLE_NAME },
  tone: { kind: "enum", values: TONE_KEYS },
  design: designSummary(),
});

// --- putting a look on, and taking one off --------------------------------------------------------

type Loose = Record<string, unknown>;
const FLAGS = new Set<string>(DESIGN_FLAGS);
/** About what is in the section, how it moves or meets the next, rather than its look: these stay unless the look sets them. */
const STAYS = /^(bgPhoto|photoFocus|cols|colsPhone|edge[A-Z]\w*|move[A-Z]\w*)$/;
/** On "all sections" the menu and the footer take colours and buttons, never big spacing or movement. */
const BAR_KEYS = /^(bg|btn|headColour$|textColour$|cardColour$)/;
const isBar = (type: string) => type === "nav" || type === "footer";
/** Layouts coloured in by themselves, whatever Page / Tint / Accent says. */
const painted = (type: string, variant: string) => type === "banner" || (isBar(type) && variant === "bold");
const toneColour = (tone: string | undefined, p: Palette) => (tone === "accent" ? p.accent : tone === "surface" ? p.surface : p.bg);

/** Whether a setting does anything on this kind of section. */
function fits(type: string, variant: string, key: string): boolean {
  const can = offers(type);
  if (key.startsWith("bg")) return takesBackground(type, variant);
  if (key.startsWith("btn")) return can.buttons;
  if (key === "align") return can.align;
  if (key === "height") return can.height;
  if (key === "gap" || key === "cols" || key === "colsPhone") return can.grid;
  if (key === "photoFocus") return can.photos;
  if (key.startsWith("photo")) return can.photoShape;
  return true;
}

const designOf = (s: SectionJson) => (s.props.design ?? {}) as Design;
const toneOf = (s: SectionJson) => (typeof s.props.tone === "string" ? s.props.tone : "default");

/**
 * The accent colour as a background of its own. The section setting of that name leaves text on
 * some cards in the wrong colour; a background works the text out for whatever it sits on.
 */
const accented = (p: Palette): Design => ({ bg: "colour", bgColour: p.accent, btnColour: p.accentInk });

/** The look a section has now: only what is set and shows, and nothing about what it hides. */
export function lookOf(section: SectionJson, p: Palette): Look {
  const { type, variant } = section;
  const tone = toneOf(section);
  let d = designOf(section);
  const toned = takesBackground(type, variant) && !painted(type, variant) && !ground(d);
  if (toned && tone === "accent") d = { ...d, ...accented(p), btnColour: d.btnColour || p.accentInk };
  const own = takesBackground(type, variant) && !!ground(d);
  const unused = new Set<string>([
    ...(d.bg === "photo" ? ["bgColour"] : ["bgPhoto", "bgTint", "bgShade", "bgFocus"]),
    ...(d.bg === "fade" ? [] : ["bgColour2", "bgDirection"]),
  ]);
  const design = Object.fromEntries(
    Object.entries(d).filter(
      ([k, v]) => v !== "" && v != null && !FLAGS.has(k) && !unused.has(k) && fits(type, variant, k) && (own || !k.startsWith("bg")),
    ),
  ) as Design;
  return toned && tone === "surface" ? { tone, design } : { design };
}

/**
 * The settings `section` ends up with when it takes `look`. What the look leaves on Auto goes back
 * to Auto; what the section hides, and settings its layout can't show, are left as they are.
 */
export function dress(section: SectionJson, look: Look, p: Palette, all = false): { tone: string; design: Record<string, Json> } {
  const { type, variant } = section;
  const takes = takesBackground(type, variant);
  const bar = all && isBar(type);
  let want = look.design as Loose;
  if (takes && painted(type, variant) && !want.bg && look.tone && look.tone !== "default") want = { ...want, bg: "colour", bgColour: toneColour(look.tone, p) };
  const photo = want.bg === "photo";
  const own = takes && !!ground(want as Design);

  const changes = (k: string) => !FLAGS.has(k) && fits(type, variant, k) && !(bar && (!BAR_KEYS.test(k) || (photo && !k.startsWith("btn"))));
  // Text colours chosen for another background don't come along to one they can't be read on.
  const on = !takes || painted(type, variant) ? null : [toneColour(look.tone, p)];
  const lost = (k: string) => {
    if (own || (k !== "headColour" && k !== "textColour")) return false;
    if (want.bg) return true;
    return all && (!on || reads(want[k] as string, on) < (k === "headColour" ? 3 : 4.5));
  };

  const next: Loose = {};
  for (const [k, v] of Object.entries(designOf(section))) if (!changes(k) || (STAYS.test(k) && want[k] === undefined)) next[k] = v;
  for (const [k, v] of Object.entries(want)) if (v !== undefined && changes(k) && !lost(k)) next[k] = v;
  const tone = takes && !own && !painted(type, variant) && !(bar && photo) ? (look.tone ?? "default") : toneOf(section);
  return { tone, design: next as Record<string, Json> };
}

const same = (a: Look, b: Look) => {
  const flat = (l: Look) => JSON.stringify([l.tone ?? "", Object.entries(l.design).sort(([x], [y]) => (x < y ? -1 : 1))]);
  return flat(a) === flat(b);
};

/** Whether using `look` would change nothing that shows. */
export function wears(section: SectionJson, look: Look, p: Palette): boolean {
  const { tone, design } = dress(section, look, p);
  return same(lookOf(section, p), lookOf({ ...section, props: { ...section.props, tone, design } }, p));
}

/** Nothing set: there is no look to save yet. */
export const isPlain = (look: Look) => !look.tone && Object.keys(look.design).length === 0;

// --- the ready-made ones ----------------------------------------------------------------------------

const away = (text: string) => (text === "#000000" ? "#ffffff" : "#000000");
/** `c`, moved away from the text colour on it only as far as it takes to read well. */
function under(text: string, c: string): string {
  for (let t = 0; t < 1; t += 0.04) if (contrast(text, mix(c, away(text), t)) >= 5.8) return mix(c, away(text), t);
  return away(text);
}

const firstThatShows = (on: string[], ...colours: string[]) => colours.find((c) => reads(c, on) >= 3) ?? textOn(on[0]);

type Ready = { key: string; name: string; make: (p: Palette, type: string) => Look };
export const LOOKS: Ready[] = [
  { key: "clean", name: "Clean", make: () => ({ design: {} }) },
  { key: "tint", name: "Soft tint", make: () => ({ tone: "surface", design: {} }) },
  { key: "bold", name: "Bold colour", make: (p) => ({ design: { ...accented(p), cardColour: mix(p.accent, away(textOn(p.accent)), 0.16) } }) },
  {
    key: "dark",
    name: "Dark",
    make: (p) => {
      // On a site that is dark already, a step darker still.
      const bgColour = luminance(p.bg) > luminance(p.ink) ? p.ink : mix(p.bg, "#000000", 0.55);
      return { design: { bg: "colour", bgColour, btnColour: firstThatShows([bgColour], p.accent, p.bg, p.ink) } };
    },
  },
  {
    key: "sunset",
    name: "Sunset fade",
    make: (p) => {
      const text = textOn(p.accent);
      // Towards the warm glow of a sunset, whatever the brand colour.
      const ends = [under(text, p.accent), under(text, mix(p.accent, "#f0643c", 0.6))];
      return { design: { bg: "fade", bgColour: ends[0], bgColour2: ends[1], bgDirection: "diagonal", cardColour: mix(ends[0], away(text), 0.16), btnColour: firstThatShows(ends, p.bg, p.ink, text) } };
    },
  },
  {
    key: "outlined",
    name: "Outlined",
    make: (p) => ({
      design: {
        btnStyle: "outline",
        // Emptied boxes; a mid-tone page keeps its own, where text has little to spare.
        ...(contrast(p.ink, p.bg) >= 6 ? { cardColour: p.bg } : {}),
        ...("cardBorder" in DESIGN_CHOICES ? { cardBorder: "thin" } : {}),
        ...("lineTop" in DESIGN_CHOICES ? { lineTop: "thin", lineBottom: "thin" } : {}),
      },
    }),
  },
  {
    key: "airy",
    name: "Airy",
    make: (_, type) => {
      const pad = type === "nav" ? 28 : 152;
      return { design: { padTop: pad, padBottom: pad, btnShape: "pill", ...(isBar(type) ? {} : { headSize: 115, gap: 40, ...(type === "contact" ? {} : { align: "center" }) }) } };
    },
  },
  {
    key: "compact",
    name: "Compact",
    make: (_, type) => {
      const pad = type === "nav" ? 8 : 44;
      return { design: { padTop: pad, padBottom: pad, btnSize: "small", ...(isBar(type) ? {} : { headSize: 80, textSize: 95, gap: 16 }) } };
    },
  },
];

/** A ready-made look for one section, in the site's colours. */
export function readyLook(ready: Ready, p: Palette, section: SectionJson): Look {
  const { type, variant } = section;
  const look = ready.make(p, type);
  const design = Object.fromEntries(Object.entries(look.design).filter(([k]) => fits(type, variant, k))) as Design;
  // A layout coloured in by itself needs its background, and a button to match, spelled out.
  if (painted(type, variant) && takesBackground(type, variant) && !design.bg) {
    const bgColour = toneColour(look.tone, p);
    const button = offers(type).buttons && design.btnStyle !== "outline" ? { btnColour: p.accent } : {};
    return { design: { ...design, bg: "colour", bgColour, ...button } };
  }
  return { ...look, design };
}
