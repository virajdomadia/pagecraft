import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { ATOMIC_KEYS, buildDoc, exportDoc, roots, type SiteContent } from "@/lib/doc/model";
import { replaceDesign, setDesign } from "@/lib/doc/ops";
import { contrast } from "@/lib/themes";
import { DESIGN_CHOICES, type Design, drawDesign } from "@/sections/design";
import { newSection, validateSection } from "@/sections/registry";
import { SECTION_TYPES } from "@/sections/types";

const steps = ["00", "40", "77", "88", "c0", "ff"];
const colours = steps.flatMap((r) => steps.flatMap((g) => steps.map((b) => `#${r}${g}${b}`)));
const style = (d: Design, type = "features", variant = "grid-3") => (drawDesign(d, type, variant).style ?? {}) as Record<string, string>;

describe("a section's own design", () => {
  it("draws nothing at all while everything is on Auto", () => {
    expect(drawDesign(undefined, "hero", "split")).toEqual({ ownGround: false });
    expect(drawDesign({ align: "", cols: null, hideText: false }, "hero", "split")).toEqual({ ownGround: false });
  });

  it("any background colour gets text, cards and muted text that can be read on it", () => {
    for (const bgColour of colours) {
      const v = style({ bg: "colour", bgColour });
      for (const text of [v["--pc-ink"], v["--pc-muted"]])
        for (const on of [bgColour, v["--pc-surface"]]) if (contrast(text, on) < 4.5) throw new Error(`${text} on ${on} (${bgColour})`);
    }
  });

  it("text on a fade reads at both ends whenever some colour could", () => {
    for (const a of colours)
      for (const b of ["#111111", "#2346f5", "#ffd400", "#ffffff"]) {
        const best = Math.max(...["#000000", "#ffffff"].map((c) => Math.min(contrast(c, a), contrast(c, b))));
        const v = style({ bg: "fade", bgColour: a, bgColour2: b });
        const got = Math.min(contrast(v["--pc-ink"], a), contrast(v["--pc-ink"], b));
        if (best >= 4.5 && got < 4.5) throw new Error(`${a} → ${b}: ${got}`);
      }
  });

  it("leaves the background alone where the layout is already a photo", () => {
    expect(drawDesign({ bg: "colour", bgColour: "#ffffff" }, "banner", "center")).toEqual({ ownGround: false });
    expect(drawDesign({ bg: "colour", bgColour: "#ffffff" }, "hero", "full").tokens).toBeUndefined();
  });

  it("cards on a fade take the end that is easier to read on", () => {
    const vars = (bgColour: string, bgColour2: string) => drawDesign({ bg: "fade", bgColour, bgColour2 }, "features", "grid-3").style as Record<string, string>;
    expect(vars("#ebe5dc", "#c5acdb")["--pc-bg"]).toBe("#ebe5dc");
    expect(vars("#7c3aed", "#1e1b4b")["--pc-surface"]).toBe("#1e1b4b");
  });

  it("a colour that isn't one never reaches the page", () => {
    const bad = "red;}body{display:none" as string;
    expect(JSON.stringify(drawDesign({ bg: "colour", bgColour: bad, headColour: bad, textColour: bad, cardColour: bad, btnColour: bad }, "hero", "split"))).not.toContain("display");
  });

  it("the editor refuses what the API would", () => {
    const s = newSection("features");
    const w = (design: Record<string, unknown>) => validateSection({ ...s, props: { ...s.props, design } } as never);
    expect(w({ bg: "fade", bgColour: "#112233", cols: 4, hidePhone: true })).toBeNull();
    for (const bad of [{ cols: 7 }, { padTop: -1 }, { headColour: "red" }, { bg: "video" }, { zIndex: 5 }]) expect(w(bad)).not.toBeNull();
  });

  it("the last setting back on Auto leaves no trace in the document", () => {
    const section = newSection("hero");
    const doc = buildDoc({ site: { name: "x", theme: {}, seo: {} }, sections: [section] } as unknown as SiteContent);
    const r = roots(doc);
    const now = () => exportDoc(doc).sections[0].props.design;
    setDesign(r, section.id, { bg: "photo", bgPhoto: { url: "/templates/cafe/hero.jpg" }, headSize: 120 });
    expect(now()).toEqual({ bg: "photo", bgPhoto: { url: "/templates/cafe/hero.jpg" }, headSize: 120 });
    setDesign(r, section.id, { bg: undefined, bgPhoto: undefined, headSize: undefined });
    expect(now()).toBeUndefined();
    replaceDesign(r, section.id, { align: "center" });
    replaceDesign(r, section.id);
    expect(exportDoc(doc).sections[0]).toEqual(section);
  });

  const tokens = (d: Design, type: string, variant = "") => drawDesign(d, type, variant).tokens;

  it("every section type can have an entrance; one by one needs a list", () => {
    for (const type of SECTION_TYPES) {
      for (const moveIn of DESIGN_CHOICES.moveIn.filter((m) => m !== "each"))
        expect(drawDesign({ moveIn }, type, "")).toEqual({ ownGround: false, tokens: "in", style: { "--d-in": `pc-in-${moveIn}` } });
      const list = ["features", "gallery", "testimonials", "pricing", "faq", "contact"].includes(type);
      expect(tokens({ moveIn: "each" }, type)).toBe(list ? "in-each" : undefined);
    }
  });

  it("a background photo moves only where there is one", () => {
    expect(tokens({ moveBg: "zoom" }, "features", "grid-3")).toBeUndefined();
    expect(tokens({ moveBg: "zoom", bg: "photo" }, "features", "grid-3")).toBeUndefined();
    expect(tokens({ moveBg: "zoom", bg: "photo", bgPhoto: { url: "/templates/cafe/hero.jpg" } }, "features", "grid-3")).toBe("bg back-zoom");
    expect(tokens({ moveBg: "drift" }, "hero", "full")).toBe("back-drift");
    expect(tokens({ moveBg: "drift" }, "hero", "split")).toBeUndefined();
  });

  it("speed means nothing until something moves", () => {
    expect(drawDesign({ moveSpeed: "calm" }, "hero", "split")).toEqual({ ownGround: false });
    expect(style({ moveSpeed: "calm", moveHover: "lift" })["--d-quick"]).toBe("420ms");
  });

  it("every movement drawn has keyframes or rules in the stylesheet", () => {
    const css = readFileSync(join(__dirname, "site.css"), "utf8");
    for (const m of DESIGN_CHOICES.moveIn) expect(css).toContain(`@keyframes pc-in-${m} {`);
    for (const t of ["words-rise", "back-zoom", "back-drift", "hover-lift", "hover-grow", "hover-glow"]) expect(css).toContain(`[data-design~="${t}"]`);
  });

  it("a movement is one plain value in the document", () => {
    for (const k of ["moveIn", "moveWords", "moveBg", "moveHover", "moveSpeed"]) expect(ATOMIC_KEYS.has(k)).toBe(true);
    const s = newSection("features");
    const w = (design: Record<string, unknown>) => validateSection({ ...s, props: { ...s.props, design } } as never);
    expect(w({ moveIn: "each", moveHover: "glow", moveSpeed: "calm" })).toBeNull();
    expect(w({ moveIn: "spin" })).not.toBeNull();
  });
});
