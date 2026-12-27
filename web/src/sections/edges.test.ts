import { createElement as h } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { SectionJson } from "@/lib/doc/model";
import { normaliseTheme, paletteOf } from "@/lib/themes";
import { isBlank } from "@/sections/blank";
import { DESIGN_CHOICES, type Design, drawDesign } from "@/sections/design";
import { EDGE_LABELS, type Edges, paintOf, shapeOf, withEdges } from "@/sections/edges";
import { newSection, REGISTRY, validateSection } from "@/sections/registry";
import type { SectionType } from "@/sections/types";

const sec = (type: SectionType, design?: Design, variant?: string): SectionJson => {
  const s = newSection(type, variant);
  return design ? { ...s, props: { ...s.props, design: design as never } } : s;
};
const edges = (s: SectionJson) => (s.props as { edges?: Edges }).edges;
const css = (s: SectionJson, k: string) => edges(s)!.style[`--e-${k}`];

describe("section edges", () => {
  it("a page with straight edges is left exactly as it is", () => {
    const list = [sec("nav"), sec("hero", { align: "center" }), sec("footer")];
    expect(withEdges(list)).toBe(list);
  });

  it("every choice has a shape and a name", () => {
    expect(EDGE_LABELS.map(([k]) => k)).toEqual([...DESIGN_CHOICES.edgeTop]);
    for (const kind of DESIGN_CHOICES.edgeTop)
      for (const size of ["", "small", "large"])
        for (const device of ["d", "p"] as const) {
          const s = shapeOf(kind, size, false, device)!;
          expect(s.px).toBeGreaterThan(5);
          for (const [, deep] of s.cuts) expect(deep >= -1e-9 && deep <= 1 + 1e-9).toBe(true);
          expect(shapeOf(kind, size, true, device)!.cuts).toHaveLength(s.cuts.length);
        }
    expect(shapeOf("wave", "", false, "p")!.px).toBeLessThan(shapeOf("wave", "", false, "d")!.px);
    expect(shapeOf("toString", "", false, "d")).toBeNull();
  });

  it("the lower section is the one cut, and both make room", () => {
    for (const [a, b] of [[{ edgeBottom: "wave" }, undefined], [undefined, { edgeTop: "wave" }]] as [Design?, Design?][]) {
      const [up, low, last] = withEdges([sec("hero", a), sec("features", b), sec("footer")]);
      expect(edges(up)!.tokens).toBe("under");
      expect(css(up, "cut-d")).toBe("none");
      expect(edges(low)!.tokens).toBe("over");
      expect(css(low, "cut-d")).toMatch(/^polygon\(/);
      // The one above reaches further than the shape is deep, so nothing can show between them.
      expect(parseInt(css(up, "out-d"))).toBe(-parseInt(css(low, "up-d")));
      expect(-parseInt(css(low, "up-d"))).toBeGreaterThan(parseInt(css(low, "in-d")));
      expect(edges(last)).toBeUndefined();
    }
  });

  it("where two shaped edges meet, the upper section's shows", () => {
    const both = withEdges([sec("hero", { edgeBottom: "torn" }), sec("features", { edgeTop: "slant" })]);
    const one = withEdges([sec("hero", { edgeBottom: "torn" }), sec("features")]);
    expect(css(both[1], "cut-d")).toBe(css(one[1], "cut-d"));
  });

  it("a section hidden on phones is skipped there, but stands in the editor", () => {
    const list = [sec("hero", { edgeBottom: "wave" }), sec("features", { hidePhone: true }), sec("cta")];
    const live = withEdges(list);
    expect(css(live[1], "cut-p")).toBe("none");
    expect(css(live[2], "cut-p")).toMatch(/^polygon/);
    expect(css(live[2], "cut-d")).toBe("none");
    expect(edges(withEdges(list, true)[2])).toBeUndefined();
  });

  it("a menu is never cut at the bottom, where it opens; a footer has no bottom edge", () => {
    expect(edges(withEdges([sec("nav", { edgeBottom: "wave" })])[0])).toBeUndefined();
    expect(edges(withEdges([sec("footer", { edgeBottom: "wave" })])[0])).toBeUndefined();
    expect(edges(withEdges([sec("nav", { edgeTop: "wave" })])[0])).toBeUndefined();
  });

  it("the slanted banner keeps its own slant on the side nobody shaped", () => {
    const [, b] = withEdges([sec("hero", { edgeBottom: "wave" }), sec("banner", undefined, "slant"), sec("cta")]);
    expect(css(b, "cut-d")).toContain("calc(100% - 72px)");
    expect(css(b, "cut-p")).toContain("calc(100% - 28px)");
  });

  it("reaches the page through any layout, and never counts as content", () => {
    for (const [type, def] of Object.entries(REGISTRY))
      for (const v of def.variants) {
        const s = withEdges([sec("cta", { edgeBottom: "wave" }), sec(type as SectionType, undefined, v.key), sec("cta", { edgeTop: "wave" })])[1];
        const html = renderToStaticMarkup(h(def.Component, { id: s.id, variant: s.variant, props: s.props as never }));
        expect(html, `${type}/${v.key}`).toContain('data-edge="over under"');
      }
    const empty = { ...sec("cta"), props: {} } as SectionJson;
    expect(isBlank(withEdges([sec("hero", { edgeBottom: "wave" }), empty])[1])).toBe(true);
  });

  it("knows when two neighbours look the same", () => {
    const p = paletteOf(normaliseTheme({}));
    const like = (d?: Design, type: SectionType = "features", v?: string) => paintOf(sec(type, d, v), p);
    expect(like()).toBe(like(undefined, "faq"));
    expect(like({ bg: "colour", bgColour: "#0F766E" })).toBe(like({ bg: "colour", bgColour: "#0f766e" }));
    expect(like({ bg: "colour", bgColour: "#0f766e" })).not.toBe(like());
    expect(like(undefined, "hero", "full")).toBeNull();
    expect(like(undefined, "nav", "bold")).toBe(like(undefined, "banner", "colour"));
  });
});

describe("lines and cards", () => {
  it("cards change only in layouts that have them", () => {
    const d: Design = { cardBorder: "thick", cardShadow: "soft", cardRadius: 0 };
    expect(drawDesign(d, "features", "grid-3").tokens).toBe("card-border card-shadow-soft card-radius");
    expect(drawDesign(d, "features", "rows")).toEqual({ ownGround: false });
  });
  it("edges and lines are checked like everything else", () => {
    expect(validateSection(sec("hero", { edgeTop: "rounded", edgeTopSize: "large", edgeTopFlip: true, lineBottom: "thin", lineColour: "#112233", cardRadius: 40 }))).toBeNull();
    for (const bad of [{ edgeTop: "spiky" }, { cardRadius: 41 }, { lineColour: "red" }, { cardShadow: "9px" }]) expect(validateSection(sec("hero", bad as Design))).not.toBeNull();
    expect(JSON.stringify(drawDesign({ lineTop: "thin", lineColour: "red;}" }, "hero", "split"))).not.toContain("red");
  });
});
