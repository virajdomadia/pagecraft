import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { brotliDecompressSync } from "node:zlib";
import { afterEach, describe, expect, it, vi } from "vitest";
import * as Y from "yjs";
import { POST } from "@/app/api/export/route";
import { exportDoc, roots, type SiteContent } from "@/lib/doc/model";
import { setTheme } from "@/lib/doc/ops";
import { BODY_FONT_KEYS, faceCss, FONT_KEYS, fontFaces, FONTS, headWeights, TEXT_CHOICES, textTokens, textVars, usedFonts } from "@/lib/fonts";
import { FONT_PAIR_KEYS, normaliseTheme, themeVars } from "@/lib/themes";
import { drawDesign } from "@/sections/design";

const WEB = join(__dirname, "..", "..");
const files = readdirSync(join(WEB, "public/fonts")).filter((f) => f.endsWith(".woff2"));
const base = { palette: "espresso", fonts: "fraunces-inter", radius: "soft" };
const theme = (more: Record<string, unknown> = {}) => normaliseTheme({ ...base, ...more });
const names = (more: Record<string, unknown>) => fontFaces(theme(more)).map((f) => f.file);

describe("a theme with only a pair", () => {
  it.each(FONT_PAIR_KEYS)("%s is drawn as it always was", (fonts) => {
    const t = theme({ fonts });
    expect(t).toEqual({ ...base, fonts });
    expect(textVars(t)).toEqual({});
    expect(textTokens(t)).toBeUndefined();
    expect(fontFaces(t)).toEqual([]);
  });
});

describe("text settings", () => {
  it("ignores what it doesn't know", () => {
    const bad = { headFont: "comic;}body{display:none", bodyFont: "anton", typeSize: "huge", headWeight: 900, headCase: "", lineSpace: null };
    expect(theme(bad)).toEqual(base); // Anton is for headings only
  });

  it("keeps the pair's other font when one is chosen", () => {
    expect(usedFonts(theme({ headFont: "lora" }))).toEqual({ head: "lora", body: "inter" });
    expect(usedFonts(theme({ bodyFont: "lora" }))).toEqual({ head: "fraunces", body: "lora" });
  });

  it("draws capitals as the font does until the owner says", () => {
    const caps = (more: Record<string, unknown>) => themeVars(theme(more))["--pc-head-transform"];
    expect(caps({ headFont: "oswald" })).toBe("uppercase");
    expect(caps({ fonts: "oswald-inter", headFont: "lora" })).toBe("none");
    expect(caps({ fonts: "oswald-inter", headCase: "typed" })).toBe("none");
    expect(caps({ headCase: "capitals" })).toBe("uppercase");
  });

  it("offers and draws only weights the font has", () => {
    expect(headWeights("anton")).toEqual({});
    expect(headWeights("fraunces")).toEqual({ bold: 700 });
    expect(headWeights("inter")).toEqual({ light: 400 });
    expect(headWeights("kalam")).toEqual({ light: 400 });
    expect(headWeights("poppins")).toEqual({ light: 400, bold: 700 });
    expect(textVars(theme({ headWeight: "light" }))).toEqual({});
    expect(textVars(theme({ headWeight: "bold" }))["--pc-hw"]).toBe("700");
    expect(textVars(theme({ headFont: "anton", headWeight: "bold" }))["--pc-hw"]).toBe("400"); // never thickened by the browser
  });

  it("multiplies with a section's own sizes", () => {
    const v = textVars(theme({ typeSize: "large" }));
    expect(v["--pc-hs"]).toBe(v["--pc-size-head"]);
    const style = drawDesign({ headSize: 120, textSize: 90 }, "hero", "split").style as Record<string, string>;
    expect(style["--pc-hs"]).toBe("calc(1.2 * var(--pc-size-head, 1))");
    expect(style["--pc-ts"]).toBe("calc(0.9 * var(--pc-size-text, 1))");
  });

  it("goes away again when set back to Auto", () => {
    const doc = new Y.Doc();
    setTheme(roots(doc), "headFont", "lora");
    expect(exportDoc(doc).site.theme).toEqual({ headFont: "lora" }); // a plain value, not a text
    setTheme(roots(doc), "headFont", "");
    expect(exportDoc(doc).site.theme).toEqual({});
  });
});

describe("font files", () => {
  it("fetches only what is used", () => {
    expect(names({ headFont: "inter", bodyFont: "karla" })).toEqual([]); // next/font has these
    expect(names({ headFont: "lora", bodyFont: "lora" })).toEqual(["lora-400-700.woff2"]);
    expect(names({ headFont: "poppins" })).toEqual(["poppins-600-devanagari.woff2", "poppins-600.woff2"]);
    expect(names({ headFont: "poppins", headWeight: "bold" })).toEqual(["poppins-700-devanagari.woff2", "poppins-700.woff2"]);
    expect(names({ bodyFont: "kalam" }).filter((f) => !f.includes("deva"))).toEqual(["kalam-400.woff2", "kalam-700.woff2"]);
  });

  it("exist, with none left over, and hold the rupee sign", () => {
    const used = new Set<string>();
    for (const k of FONT_KEYS) {
      expect(existsSync(join(WEB, `public/fonts/preview/${k}.woff2`)), k).toBe(true);
      const weights = ["", ...TEXT_CHOICES.headWeight];
      const themes = [...weights.map((headWeight) => theme({ headFont: k, headWeight })), ...(FONTS[k].body ? [theme({ bodyFont: k })] : [])];
      for (const f of themes.flatMap(fontFaces)) used.add(f.file);
    }
    expect([...used].sort()).toEqual([...files].sort());
    // Lora has no ₹ of its own: Georgia's shows, like the pairs' fonts.
    expect(files.filter((f) => !f.includes("devanagari") && !codePoints(f).has(0x20b9))).toEqual(["lora-400-700.woff2"]);
    for (const f of files.filter((x) => x.includes("devanagari"))) expect(codePoints(f).has(0x939), f).toBe(true);
  });

  it("splits a Hindi font so Latin pages skip the Hindi file", () => {
    const css = faceCss(fontFaces(theme({ headFont: "mukta" })), "/fonts/");
    const [hindi, latin] = css.split("\n");
    expect(hindi).toMatch(/url\(\/fonts\/mukta-600-devanagari\.woff2\).*unicode-range:U\+0900-097F/);
    expect(hindi).not.toContain("U+20B9");
    expect(latin).toMatch(/mukta-600\.woff2.*U\+20B9/);
  });
});

describe("the static export", () => {
  afterEach(() => vi.unstubAllEnvs());
  const run = async (more: Record<string, unknown>) => {
    vi.stubEnv("REVALIDATE_SECRET", "s3cret");
    vi.spyOn(process, "cwd").mockReturnValue(WEB);
    const content = (JSON.parse(readFileSync(join(WEB, "../api/app/seed/templates/cafe.json"), "utf8")) as { content: SiteContent }).content;
    content.site.theme = { ...base, ...more } as Record<string, string>;
    const res = await POST(new Request("http://x/api/export", { method: "POST", body: JSON.stringify({ secret: "s3cret", content, url: "" }) }));
    expect(res.status).toBe(200);
    return (await res.json()) as { html: string; css: string; fonts: Record<string, string> };
  };
  const faces = (css: string) => css.match(/@font-face\{[^}]*\}/g) ?? [];

  it("ships a pair as it did", async () => {
    const { html, css, fonts } = await run({});
    expect(Object.keys(fonts)).toEqual(["fonts/fraunces-600-700.woff2", "fonts/inter-400-600.woff2"]);
    expect(faces(css)).toHaveLength(2);
    expect(css).toContain('.pc-site{--pcf-fraunces:"pc-fraunces";--pcf-inter:"pc-inter"}');
    expect(html).not.toContain("data-text");
  });

  it("ships exactly the chosen fonts, each with its rule", async () => {
    const { html, css, fonts } = await run({ headFont: "baloo2", bodyFont: "karla", typeSize: "large" });
    expect(Object.keys(fonts).sort()).toEqual(["fonts/baloo2-400-700-devanagari.woff2", "fonts/baloo2-400-700.woff2", "fonts/karla-400-600.woff2"]);
    for (const [path, data] of Object.entries(fonts)) {
      expect(path).toMatch(/^fonts\/[a-z0-9-]+\.woff2$/); // what api/app/services/export.py lets into the zip
      expect(Buffer.from(data, "base64").subarray(0, 4).toString()).toBe("wOF2");
      expect(faces(css).filter((f) => f.includes(path))).toHaveLength(1);
    }
    expect(faces(css).filter((f) => f.includes("unicode-range"))).toHaveLength(2);
    expect(css).toContain('--pcf-karla:"pc-karla"');
    expect(html).toContain("--pc-font-head:pc-baloo2, system-ui, sans-serif");
    expect(html).toContain('data-text="own size lines"');
  });

  it("needs no pair font when both are chosen", async () => {
    const { css, fonts } = await run({ headFont: "anton", bodyFont: "lora" });
    expect(Object.keys(fonts).sort()).toEqual(["fonts/anton-400.woff2", "fonts/lora-400-700.woff2"]);
    expect(css).not.toContain("--pcf-");
  });
});

it("has about twenty fonts, most of them fine for reading", () => {
  expect(FONT_KEYS).toHaveLength(22);
  expect(BODY_FONT_KEYS.length).toBeGreaterThan(10);
});

/** The characters a woff2 file holds, from its cmap table. */
function codePoints(name: string): Set<number> {
  const b = readFileSync(join(WEB, "public/fonts", name));
  let p = 48;
  const num = () => {
    for (let r = 0; ; ) {
      const x = b[p++];
      r = r * 128 + (x & 127);
      if (!(x & 128)) return r;
    }
  };
  let end = 0;
  let cmap = 0;
  for (let i = b.readUInt16BE(12); i > 0; i--) {
    const flags = b[p++];
    const tag = flags & 63;
    if (tag === 63) p += 4;
    const plain = tag === 10 || tag === 11 ? flags >> 6 === 3 : flags >> 6 === 0; // glyf, loca: the other way round
    const length = num();
    if (tag === 0) cmap = end;
    end += plain ? length : num();
  }
  const d = brotliDecompressSync(b.subarray(p, p + b.readUInt32BE(20))).subarray(cmap);
  const out = new Set<number>();
  const add = (from: number, to: number) => {
    for (let c = from; c <= to; c++) out.add(c);
  };
  for (let i = 0; i < d.readUInt16BE(2); i++) {
    const t = d.subarray(d.readUInt32BE(8 + i * 8));
    if (t.readUInt16BE(0) === 12) for (let j = 0; j < t.readUInt32BE(12); j++) add(t.readUInt32BE(16 + j * 12), t.readUInt32BE(20 + j * 12));
    if (t.readUInt16BE(0) === 4) {
      const segments = t.readUInt16BE(6);
      for (let j = 0; j < segments; j += 2) add(t.readUInt16BE(16 + segments + j), t.readUInt16BE(14 + j));
    }
  }
  return out;
}
