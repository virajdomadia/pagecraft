import type { SectionJson } from "@/lib/doc/model";
import type { Palette } from "@/lib/themes";
import { type Design, ground, takesBackground } from "@/sections/design";

/**
 * The shape where one section meets the next. The lower section always does the work: it slides up
 * over the end of the one above and its own top is cut (`clip-path`), so what shows through is the
 * real neighbour, whatever its colour, fade or photo. Both get matching room for their content. A
 * bottom edge is therefore the next section's cut, and needs the whole page to draw: `withEdges`.
 */

export const EDGE_LABELS: [string, string][] = [
  ["wave", "Wave"],
  ["curve", "Curve"],
  ["slant", "Slant"],
  ["zigzag", "Zigzag"],
  ["torn", "Torn paper"],
  ["scallops", "Scallops"],
  ["rounded", "Round corners"],
];
/** These look different the other way round. */
export const FLIPS = new Set(["wave", "curve", "slant", "scallops"]);
/** Nothing sits above a menu or below a footer worth shaping. */
export const edgeSides = (type: string) => ({ top: type !== "nav", bottom: type !== "footer" });

/** Height in px (small, medium, large), and the share of it a phone gets. */
const SIZE: Record<string, [number, number, number, number]> = {
  wave: [32, 56, 96, 0.5],
  curve: [36, 72, 120, 0.45],
  slant: [36, 72, 120, 0.45],
  zigzag: [12, 20, 32, 0.7],
  torn: [14, 24, 38, 0.65],
  scallops: [16, 26, 40, 0.7],
  rounded: [28, 48, 80, 0.6],
};
const SIZES = ["small", "medium", "large"];

type Device = "d" | "p";
/** `cuts`: across (a css length) and how deep the owner is cut there, 0 to 1. */
type Shape = { px: number; cuts: [string, number][] };

const at = (x: number) => `${+(x * 100).toFixed(2)}%`;
const curve = (steps: number, f: (x: number) => number): [string, number][] => Array.from({ length: steps + 1 }, (_, i) => [at(i / steps), f(i / steps)]);

/** The same tear every time, on the server and in the browser. */
function tear(steps: number): [string, number][] {
  let seed = 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const slow = Array.from({ length: Math.ceil(steps / 5) + 2 }, random);
  return Array.from({ length: steps + 1 }, (_, i) => {
    const k = i / 5;
    const a = slow[Math.floor(k)];
    const drift = a + (slow[Math.floor(k) + 1] - a) * (k % 1);
    const x = i === 0 || i === steps ? i / steps : (i + (random() - 0.5) * 0.7) / steps;
    return [at(x), 0.62 * drift + 0.38 * random()];
  });
}

export function shapeOf(kind: string | undefined, size: string | undefined, flip: boolean | undefined, device: Device): Shape | null {
  const spec = Object.hasOwn(SIZE, kind ?? "") && SIZE[kind!];
  if (!spec) return null;
  const phone = device === "p";
  const px = Math.round(spec[Math.max(0, SIZES.indexOf(size || "medium"))] * (phone ? spec[3] : 1));
  const across = phone ? 390 : 1280;
  const turned = Boolean(flip) && FLIPS.has(kind!);
  switch (kind) {
    case "wave": {
      const f = (x: number) => 0.5 + 0.4 * Math.sin(3 * Math.PI * x + 0.6) + 0.1 * Math.sin(5 * Math.PI * x + 2);
      return { px, cuts: curve(48, (x) => f(turned ? 1 - x : x)) };
    }
    case "curve":
      return { px, cuts: curve(40, (x) => (turned ? 1 - (2 * x - 1) ** 2 : (2 * x - 1) ** 2)) };
    case "slant":
      return { px, cuts: curve(1, (x) => (turned ? 1 - x : x)) };
    case "zigzag":
      return { px, cuts: curve(2 * Math.round(across / (px * 2.2)), (x) => x).map(([x], i) => [x, i % 2 ? 0 : 1]) };
    case "torn":
      return { px, cuts: tear(phone ? 44 : 110) };
    case "scallops": {
      const n = Math.round(across / (px * 2.4));
      return {
        px,
        // Even steps around each half circle, so its steep sides stay round.
        cuts: Array.from({ length: n * 12 + 1 }, (_, i) => {
          const a = ((i % 12) / 12) * Math.PI;
          const deep = 1 - Math.sin(a);
          return [at((Math.floor(i / 12) + (1 - Math.cos(a)) / 2) / n), turned ? 1 - deep : deep];
        }),
      };
    }
    default: {
      const arc = Array.from({ length: 13 }, (_, i) => {
        const a = (i / 12) * (Math.PI / 2);
        return [px * (1 - Math.sin(a)), 1 - Math.cos(a)] as const; // from the flat part to the side
      });
      return {
        px,
        cuts: [
          ...arc.map(([x, deep]): [string, number] => [`${+x.toFixed(1)}px`, deep]).reverse(),
          ...arc.map(([x, deep]): [string, number] => [`calc(100% - ${+x.toFixed(1)}px)`, deep]),
        ],
      };
    }
  }
}

const n1 = (v: number) => +v.toFixed(1);
/** Far past the box on every side that isn't cut: no soft hairline there, and menus still open. */
const FAR = "calc(100% + 100vh)";

/** `top`: the line's distance from the top edge; `bottom`: from the bottom edge. */
function polygon(top: [string, number][] | null, bottom: [string, number][] | null): string {
  if (!top && !bottom) return "none";
  const t = top ? top.map(([x, y]) => `${x} ${n1(y)}px`) : ["0% -100vh", "100% -100vh"];
  const b = bottom ? bottom.map(([x, y]) => `${x} calc(100% - ${n1(y)}px)`).reverse() : [`100% ${FAR}`, `0% ${FAR}`];
  const y = (p: string) => p.slice(p.indexOf(" ", p.startsWith("calc") ? p.indexOf(")") : 0));
  // One step out at each side, so the sides themselves are never cut.
  return `polygon(${[`-9px${y(t[0])}`, ...t, `calc(100% + 9px)${y(t[t.length - 1])}`, `calc(100% + 9px)${y(b[0])}`, ...b, `-9px${y(b[b.length - 1])}`].join(",")})`;
}

export type Edges = { tokens: string; style: Record<string, string> };

const look = (s: SectionJson) => (s.props.design ?? {}) as Design;
const slanted = (s: SectionJson) => s.type === "banner" && s.variant === "slant";
/** How far the upper section carries on under the line, so no gap can open between the two. */
const UNDER = 2;

type Side = { cut: string; up: number; in: number; out: number; over: boolean; under: boolean };

function sides(list: SectionJson[], device: Device): Map<string, Side> {
  const top = (s: SectionJson) => (edgeSides(s.type).top ? shapeOf(look(s).edgeTop, look(s).edgeTopSize, look(s).edgeTopFlip, device) : null);
  const bottom = (s: SectionJson) => (edgeSides(s.type).bottom ? shapeOf(look(s).edgeBottom, look(s).edgeBottomSize, look(s).edgeBottomFlip, device) : null);
  /** The line between `i - 1` and `i`; the upper section's own bottom edge comes first. */
  const meet = (i: number) => {
    if (i < 1 || i >= list.length) return null;
    const upper = bottom(list[i - 1]);
    const shape = upper ?? top(list[i]);
    return shape && { px: shape.px, line: shape.cuts.map(([x, c]): [string, number] => [x, shape.px * (upper ? 1 - c : c)]), upper: Boolean(upper), corners: shape.cuts[0][0].endsWith("px") };
  };
  /** Only its corners are cut, so the owner of a rounded edge hardly needs more room. */
  const room = (px: number, owner: boolean, corners: boolean) => Math.round(px * (owner && corners ? 0.3 : 1));

  return new Map(
    list.map((s, i) => {
      const above = meet(i);
      const below = meet(i + 1);
      // The page's own first and last edge: the page background shows there.
      const first = i === 0 ? top(s) : null;
      const last = i === list.length - 1 && s.type !== "nav" ? bottom(s) : null; // cut, a menu couldn't open
      let t = above?.line ?? first?.cuts.map(([x, c]): [string, number] => [x, first.px * c]) ?? null;
      let b = last?.cuts.map(([x, c]): [string, number] => [x, last.px * c]) ?? null;
      const over = Boolean(t);
      const under = Boolean(below || b);
      const slant = slanted(s);
      if (slant) {
        // The side nobody shaped keeps the slant this layout comes with (site.css).
        const h = device === "p" ? 28 : 72;
        t ??= [["0%", h], ["100%", 0]];
        if (!under) b = [["0%", 0], ["100%", h]];
      }
      const out = below ? room(below.px, below.upper, below.corners) : last ? room(last.px, true, last.cuts[0][0].endsWith("px")) : 0;
      return [
        s.id,
        {
          cut: polygon(t, b),
          up: above ? above.px + UNDER : 0,
          // The slanted banner already keeps its words well away from both edges.
          in: slant ? 0 : above ? room(above.px, !above.upper, above.corners) : first ? room(first.px, true, first.cuts[0][0].endsWith("px")) : 0,
          out: (slant ? 0 : out) + (below ? UNDER : 0),
          over,
          under,
        },
      ];
    }),
  );
}

/**
 * The sections with `props.edges` on those a shaped edge touches; the same array when none is.
 * `all`: sections hidden on a phone or computer still stand there (the editor).
 */
export function withEdges(sections: SectionJson[], all = false): SectionJson[] {
  if (!sections.some((s) => look(s).edgeTop || look(s).edgeBottom)) return sections;
  const on = (flag: "hideDesktop" | "hidePhone") => (all ? sections : sections.filter((s) => !look(s)[flag]));
  const d = sides(on("hideDesktop"), "d");
  const p = sides(on("hidePhone"), "p");
  return sections.map((s) => {
    const both = [d.get(s.id), p.get(s.id)];
    const tokens = (["over", "under"] as const).filter((t) => both.some((x) => x?.[t]));
    if (!tokens.length) return s;
    const style: Record<string, string> = {};
    for (const [k, x] of [["d", both[0]], ["p", both[1]]] as const) {
      style[`--e-cut-${k}`] = x?.cut ?? "none";
      style[`--e-up-${k}`] = `${-(x?.up ?? 0) || 0}px`;
      style[`--e-in-${k}`] = `${x?.in ?? 0}px`;
      style[`--e-out-${k}`] = `${x?.out ?? 0}px`;
    }
    return { ...s, props: { ...s.props, edges: { tokens: tokens.join(" "), style } } };
  });
}

/** What a section is painted with, to tell when two neighbours look the same; null when it's a photo. */
export function paintOf(s: SectionJson, p: Palette): string | null {
  const key = `${s.type}/${s.variant}`;
  const d = look(s);
  if (takesBackground(s.type, s.variant)) {
    if (d.bg === "photo" && d.bgPhoto?.url) return null;
    const own = ground(d);
    if (own) return `${own.join()}${own.length > 1 ? d.bgDirection || "down" : ""}`.toLowerCase();
  }
  if (key === "hero/full" || key === "hero/panel" || key === "hero/panel-center") return null;
  if (s.type === "banner") return ["colour", "strip"].includes(s.variant) ? p.accent.toLowerCase() : null;
  if (key === "nav/bold" || key === "footer/bold" || s.props.tone === "accent") return p.accent.toLowerCase();
  return (s.props.tone === "surface" ? p.surface : p.bg).toLowerCase();
}
