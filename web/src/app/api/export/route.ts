import { readFile } from "node:fs/promises";
import path from "node:path";
import { createElement as h } from "react";
import { NextResponse } from "next/server";
import { Badge } from "@/components/renderer/Badge";
import type { SiteContent } from "@/lib/doc/model";
import { FONT_FILES, fontVars } from "@/lib/font-pairs";
import { faceCss, fontFaces, textTokens, usedFonts } from "@/lib/fonts";
import { secretOk } from "@/lib/secret";
import { normaliseTheme, paletteOf, themeVars } from "@/lib/themes";
import { withoutBlanks } from "@/sections/blank";
import { withEdges } from "@/sections/edges";
import { isSectionType, REGISTRY } from "@/sections/registry";

/**
 * D3, static export (04 §12b): the API sends `{ secret, content, seo, badge, url }` with every
 * image already rewritten to `images/…`; this renders the same section components the published
 * page uses (SiteRenderer's markup, minus next/font, which doesn't run in a route) to `index.html`, and returns it with one `styles.css` (Tailwind's preflight + the site
 * stylesheet + @font-face rules for the site's two fonts) and their files. The API zips it.
 */
export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const root = process.cwd();
const read = (p: string) => readFile(path.join(root, p));

// The published page's SiteScript, as plain JS: lightbox and menu. A copy on disk can't post
// the contact form (no API), so it points people at the live page instead.
const script = (url: string) => `(function(){
document.addEventListener("click",function(e){var t=e.target;if(!t||!t.closest)return;
var m=t.closest(".pc-nav__menu a");if(m){var d=m.closest("details");if(d)d.removeAttribute("open");}
var a=t.closest("a[data-pc-lightbox]");if(!a||e.metaKey||e.ctrlKey||e.shiftKey||typeof HTMLDialogElement==="undefined")return;
e.preventDefault();var img=a.querySelector("img"),dl=document.createElement("dialog");dl.className="pc-lightbox";
dl.setAttribute("aria-label",(img&&img.alt)||"Photo");var f=document.createElement("img");f.src=a.href;f.alt=img?img.alt:"";
var c=document.createElement("button");c.type="button";c.textContent="Close";c.addEventListener("click",function(){dl.close();});
dl.append(f,c);dl.addEventListener("close",function(){dl.remove();a.focus();});
dl.addEventListener("click",function(ev){if(ev.target===dl)dl.close();});a.closest(".pc-site").append(dl);dl.showModal();c.focus();});
document.addEventListener("submit",function(e){var f=e.target&&e.target.closest&&e.target.closest("form[data-pc-contact]");if(!f)return;
e.preventDefault();var s=f.querySelector(".pc-form__status");if(!s)return;var l=document.createElement("a");l.href=l.textContent=${JSON.stringify(url)};
s.textContent="This copy of the page can't send messages. Send yours from ";s.append(l,".");});
})();`;

export async function POST(request: Request) {
  if (!process.env.REVALIDATE_SECRET)
    return NextResponse.json({ error: { code: "unavailable", message: "Export is not configured" } }, { status: 503 });
  let body: { secret?: unknown; content?: SiteContent; seo?: { title?: string; description?: string }; badge?: unknown; url?: unknown };
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: { code: "validation", message: "JSON body required" } }, { status: 422 });
  }
  if (!secretOk(body.secret)) return NextResponse.json({ error: { code: "unauthorized", message: "Bad secret" } }, { status: 401 });
  const content = body.content;
  if (!content?.site || !Array.isArray(content.sections))
    return NextResponse.json({ error: { code: "validation", message: "content required" } }, { status: 422 });

  // Imported here, not at the top: Next refuses a static react-dom/server import in app/ code.
  const { renderToStaticMarkup } = await import("react-dom/server");
  const theme = normaliseTheme(content.site.theme);
  const sections = withEdges(withoutBlanks(content.sections));
  const firstVisual = sections.findIndex((s) => s.type === "hero");
  const title = body.seo?.title || content.site.name;
  const description = body.seo?.description;
  const url = typeof body.url === "string" ? body.url : "";
  const page = h(
    "html",
    { lang: "en" },
    h(
      "head",
      null,
      h("meta", { charSet: "utf-8" }),
      h("meta", { name: "viewport", content: "width=device-width, initial-scale=1" }),
      h("title", null, title),
      description ? h("meta", { name: "description", content: description }) : null,
      h("meta", { property: "og:title", content: title }),
      h("meta", { name: "theme-color", content: paletteOf(theme).bg }),
      h("link", { rel: "stylesheet", href: "styles.css" }),
    ),
    h(
      "body",
      null,
      h(
        "main",
        { className: "pc-site", style: { ...fontVars(theme.fonts), ...themeVars(theme) }, "data-text": textTokens(theme) },
        sections.map((s, i) =>
          isSectionType(s.type)
            ? h(REGISTRY[s.type].Component, { key: s.id, id: s.id, variant: s.variant, props: s.props, priority: i === firstVisual })
            : null,
        ),
        body.badge === true ? h(Badge) : null,
      ),
      h("script", { dangerouslySetInnerHTML: { __html: script(url) } }),
    ),
  );
  const html = `<!doctype html>${renderToStaticMarkup(page)}`;

  // Fonts from the pairs live in src/assets/fonts behind a variable; the rest in public/fonts.
  const used = usedFonts(theme);
  const vars = [...new Set([used.head, used.body])].map((k) => `--pcf-${k}`).filter((v) => v in FONT_FILES);
  const fonts: Record<string, string> = {};
  const faces: string[] = [];
  for (const v of vars) {
    const { file, weight } = FONT_FILES[v];
    fonts[`fonts/${file}`] = (await read(`src/assets/fonts/${file}`)).toString("base64");
    const family = `pc${v.slice(5)}`; // --pcf-inter → pc-inter
    faces.push(`@font-face{font-family:"${family}";src:url("fonts/${file}") format("woff2");font-weight:${weight};font-display:swap}`);
  }
  for (const f of fontFaces(theme)) {
    fonts[`fonts/${f.file}`] = (await read(`public/fonts/${f.file}`)).toString("base64");
    faces.push(faceCss([f], "fonts/"));
  }
  const css = [
    (await read("node_modules/tailwindcss/preflight.css")).toString(),
    "html{-webkit-text-size-adjust:100%}body{margin:0;-webkit-font-smoothing:antialiased}",
    faces.join("\n"),
    vars.length ? `.pc-site{${vars.map((v) => `${v}:"pc${v.slice(5)}"`).join(";")}}` : "",
    (await read("src/sections/site.css")).toString(),
  ].join("\n");
  return NextResponse.json({ html, css, fonts });
}
