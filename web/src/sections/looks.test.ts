import { describe, expect, it } from "vitest";
import * as Y from "yjs";
import { buildDoc, exportDoc, LOCAL, roots, type SavedStyle, type SectionJson, type SiteContent } from "@/lib/doc/model";
import { addStyle, removeStyle, renameStyle, replaceContent, setStyleLook, wearLook } from "@/lib/doc/ops";
import { contrast, customPalette, type Palette, PALETTE_KEYS, PALETTES } from "@/lib/themes";
import { type Design, DESIGN_CHOICES, DESIGN_COLOURS, DESIGN_FLAGS, DESIGN_RANGES, drawDesign, ground } from "@/sections/design";
import { dress, isPlain, lookOf, LOOKS, readyLook, styleSchema, wears } from "@/sections/looks";
import { newSection, REGISTRY, validateSection } from "@/sections/registry";
import { SECTION_TYPES } from "@/sections/types";

const site = { name: "x", theme: { palette: "espresso", fonts: "fraunces-inter", radius: "soft" }, seo: {} };
const p = PALETTES.espresso;
const every = SECTION_TYPES.flatMap((t) => REGISTRY[t].variants.map((v) => newSection(t, v.key)));
const having = (s: SectionJson, props: Record<string, unknown>) => ({ ...s, props: { ...s.props, ...props } }) as SectionJson;
const put = (s: SectionJson, look: Parameters<typeof dress>[1], all = false) => {
  const { tone, design } = dress(s, look, p, all);
  return having(s, { tone, design });
};
const designOf = (s: SectionJson) => s.props.design as Record<string, unknown>;

const steps = ["00", "88", "ff"];
const colours = steps.flatMap((r) => steps.flatMap((g) => steps.map((b) => `#${r}${g}${b}`)));
const palettes: Palette[] = [
  ...PALETTE_KEYS.map((k) => PALETTES[k]),
  ...colours.flatMap((a) => ["#ffffff", "#f3e9d8", "#8a8f98", "#1b2a4a", "#000000", a].map((b) => customPalette(a, b))),
];

/** Every setting there is, so one added later is covered too. */
const everything = {
  ...Object.fromEntries(Object.entries(DESIGN_CHOICES).map(([k, v]) => [k, v[0]])),
  ...Object.fromEntries(DESIGN_COLOURS.map((k) => [k, "#123456"])),
  ...Object.fromEntries(Object.entries(DESIGN_RANGES).map(([k, [, hi]]) => [k, hi])),
  ...Object.fromEntries(DESIGN_FLAGS.map((k) => [k, true])),
} as Design;

describe("ready-made looks", () => {
  it("can be read in every palette and any colours of the owner's", () => {
    for (const q of palettes)
      for (const l of LOOKS) {
        const look = readyLook(l, q, newSection("pricing"));
        const v = (drawDesign(look.design, "pricing", "cards").style ?? {}) as Record<string, string>;
        const own = ground(look.design);
        const on = own ?? [look.tone === "surface" ? q.surface : q.bg];
        const text = own ? [v["--pc-ink"], v["--pc-muted"]] : [q.ink, q.muted];
        const cards = [...(own ? [v["--pc-surface"]] : []), ...(v["--d-card"] ? [v["--d-card"]] : [])];
        const worst = Math.min(...text.flatMap((t) => [...on, ...(own ? cards : [])].map((c) => contrast(t, c))));
        const card = v["--d-card"] ? Math.min(contrast(v["--d-card-ink"], v["--d-card"]), contrast(v["--d-card-muted"], v["--d-card"])) : 21;
        const label = v["--d-btn"]?.startsWith("#") ? contrast(v["--d-btn-ink"], v["--d-btn"]) : 21;
        if (Math.min(worst, card, label) < 4.5) throw new Error(`${l.name} on ${q.name} ${q.bg} ${q.accent}: ${worst} ${card} ${label}`);
        // The button is seen, not only its words.
        if (look.design.btnColour && Math.min(...on.map((c) => contrast(look.design.btnColour!, c))) < 3) throw new Error(`${l.name}: button lost on ${q.name} ${q.bg} ${q.accent}`);
      }
  });

  it("publish on every layout, and show as chosen once used", () => {
    for (const s of every)
      for (const l of LOOKS) {
        const look = readyLook(l, p, s);
        const next = put(s, look);
        if (s.variant === REGISTRY[s.type as "nav"].variants[0].key) expect(validateSection(next)).toBeNull();
        expect(wears(next, look, p), `${l.name} on ${s.type}/${s.variant}`).toBe(true);
      }
  });

  it("replace the look, but keep what is hidden, the columns, and the owner's own photo", () => {
    const before = having(newSection("pricing"), {
      design: { bg: "photo", bgPhoto: { url: "/templates/cafe/hero.jpg" }, bgShade: 20, headColour: "#ffffff", padTop: 8, cols: 2, hideKicker: true, hidePhone: true },
    });
    const next = put(before, readyLook(LOOKS[0], p, before));
    expect(designOf(next)).toEqual({ bgPhoto: { url: "/templates/cafe/hero.jpg" }, cols: 2, hideKicker: true, hidePhone: true });
    expect(ground(designOf(next) as Design)).toBeUndefined();
  });
});

describe("saved styles", () => {
  it("save every setting but show / hide, and put them all on another section", () => {
    for (const s of every) {
      const from = having(s, { design: everything });
      const look = lookOf(from, p);
      expect(Object.keys(look.design).filter((k) => k.startsWith("hide"))).toEqual([]);
      expect(styleSchema.safeParse({ id: "i_1", name: "x", ...look }).success).toBe(true);
      expect(lookOf(put(s, look), p)).toEqual(look);
    }
    const all = lookOf(having(newSection("gallery"), { design: everything }), p).design;
    const drawn = (d: Design) => drawDesign(d, "gallery", "grid").tokens!.split(" ").filter((t) => !t.startsWith("hide"));
    expect(drawn(all)).toEqual(drawn(everything));
  });

  it("carry Page / Tint / Accent, and a background photo only when it shows", () => {
    const tinted = having(newSection("faq"), { tone: "surface", design: { bgPhoto: { url: "/templates/cafe/hero.jpg" }, hideKicker: true } });
    expect(lookOf(tinted, p)).toEqual({ tone: "surface", design: {} });
    expect(put(newSection("features"), lookOf(tinted, p)).props.tone).toBe("surface");
    expect(isPlain(lookOf(newSection("features"), p))).toBe(true);
    const accent = lookOf(having(newSection("cta"), { tone: "accent" }), p);
    expect(accent).toEqual({ design: { bg: "colour", bgColour: p.accent, btnColour: p.accentInk } });
    expect(wears(having(newSection("cta"), { tone: "accent" }), accent, p)).toBe(true);
    const photo = { bg: "photo", bgPhoto: { url: "/templates/cafe/hero.jpg" }, bgShade: 30 };
    expect(lookOf(having(newSection("faq"), { tone: "accent", design: photo }), p)).toEqual({ design: photo });
  });

  it("on all sections: skips what a section can't show, and is gentle with the menu and footer", () => {
    const style = { design: { bg: "colour", bgColour: "#112233", headColour: "#ffeecc", cols: 3, padTop: 200, photoShape: "circle", btnShape: "pill", align: "right" } as Design };
    const got = (s: SectionJson) => designOf(put(s, style, true));
    expect(got(newSection("nav"))).toEqual({ bg: "colour", bgColour: "#112233", headColour: "#ffeecc", btnShape: "pill" });
    expect(got(newSection("footer"))).toEqual({ bg: "colour", bgColour: "#112233", headColour: "#ffeecc" });
    expect(got(newSection("faq"))).toEqual({ bg: "colour", bgColour: "#112233", headColour: "#ffeecc", cols: 3, padTop: 200, align: "right" });
    // Words over a layout's own photo keep their own colour.
    expect(got(newSection("hero", "full"))).toEqual({ padTop: 200, photoShape: "circle", btnShape: "pill", align: "right" });
    expect(got(having(newSection("cta"), { design: { hidePhone: true, height: 50 } }))).toMatchObject({ hidePhone: true });
    const photo = { design: { bg: "photo", bgPhoto: { url: "/templates/cafe/hero.jpg" }, btnShape: "pill" } as Design };
    expect(designOf(put(newSection("nav"), photo, true))).toEqual({ btnShape: "pill" });
    // A white heading saved from a photo layout must not vanish on a white page.
    expect(designOf(put(newSection("faq"), { design: { headColour: "#ffffff" } }, true))).toEqual({});
    for (const s of every) expect(validateSection(put(s, style, true))).toBeNull();
  });

  const style = (id: string, name = id): SavedStyle => ({ id, name, design: { bg: "colour", bgColour: "#112233" } });
  const content = () => ({ site, sections: [newSection("nav"), newSection("hero"), newSection("faq")] }) as unknown as SiteContent;

  it("live in the document: added, updated, renamed, deleted, and gone without a trace", () => {
    const start = content();
    const doc = buildDoc(start);
    const r = roots(doc);
    addStyle(r, style("i_a", "Dark"));
    renameStyle(r, "i_a", "Darker");
    setStyleLook(r, "i_a", { tone: "surface", design: { cols: 2 } });
    expect(exportDoc(doc).site.styles).toEqual([{ id: "i_a", name: "Darker", tone: "surface", design: { cols: 2 } }]);
    setStyleLook(r, "i_a", { design: {} });
    expect(exportDoc(doc).site.styles).toEqual([{ id: "i_a", name: "Darker", design: {} }]);
    expect(exportDoc(buildDoc(exportDoc(doc)))).toEqual(exportDoc(doc));
    const saved = exportDoc(doc);
    removeStyle(r, "i_a");
    expect(exportDoc(doc)).toEqual(start);
    replaceContent(r, saved); // restoring a version brings its styles back
    expect(exportDoc(doc)).toEqual(saved);
  });

  it("two people each saving the first style keep both", () => {
    const base = Y.encodeStateAsUpdate(buildDoc(content()));
    const [a, b] = [new Y.Doc(), new Y.Doc()];
    for (const d of [a, b]) Y.applyUpdate(d, base);
    addStyle(roots(a), style("i_a"));
    addStyle(roots(b), style("i_b"));
    Y.applyUpdate(a, Y.encodeStateAsUpdate(b));
    Y.applyUpdate(b, Y.encodeStateAsUpdate(a));
    expect(exportDoc(a)).toEqual(exportDoc(b));
    expect(exportDoc(a).site.styles!.map((s) => s.id).sort()).toEqual(["i_a", "i_b"]);

    // Renamed by both at once: one of the names, whole. Deleted while the other updates it: gone.
    renameStyle(roots(a), "i_a", "Evening");
    renameStyle(roots(b), "i_a", "Morning");
    removeStyle(roots(a), "i_b");
    setStyleLook(roots(b), "i_b", { design: { cols: 2 } });
    Y.applyUpdate(a, Y.encodeStateAsUpdate(b));
    Y.applyUpdate(b, Y.encodeStateAsUpdate(a));
    expect(exportDoc(a)).toEqual(exportDoc(b));
    expect(exportDoc(a).site.styles).toHaveLength(1);
    expect(["Evening", "Morning"]).toContain(exportDoc(a).site.styles![0].name);
  });

  it("on all sections is one undo step, and so is saving", () => {
    const doc = buildDoc(content());
    const r = roots(doc);
    const undo = new Y.UndoManager([r.site, r.sections, r.styles], { trackedOrigins: new Set([LOCAL]), captureTimeout: 400 });
    const start = exportDoc(doc);
    const step = (fn: () => void) => {
      undo.stopCapturing();
      doc.transact(fn, LOCAL);
      undo.stopCapturing();
    };
    step(() => addStyle(r, style("i_a")));
    const saved = exportDoc(doc);
    step(() => {
      for (const s of saved.sections) wearLook(r, s.id, dress(s, style("i_a") as never, p, true));
    });
    expect(exportDoc(doc).sections.every((s) => (s.props.design as Design).bgColour === "#112233")).toBe(true);
    undo.undo();
    expect(exportDoc(doc)).toEqual(saved);
    undo.undo();
    expect(exportDoc(doc)).toEqual(start);
  });

  it("the editor refuses what the API would", () => {
    const good = style("i_a");
    expect(styleSchema.safeParse(good).success).toBe(true);
    for (const bad of [{ name: "x".repeat(41) }, { id: "no spaces" }, { tone: "loud" }, { design: { headColour: "red" } }, { design: undefined }, { extra: 1 }])
      expect(styleSchema.safeParse({ ...good, ...bad }).success).toBe(false);
  });
});
