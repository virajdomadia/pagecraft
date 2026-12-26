import * as Y from "yjs";
import { getAt, type Json, type Path, type roots, type SavedStyle, type SectionJson, setField, type SiteContent, toY, withFreshIds } from "@/lib/doc/model";
import type { TextKey } from "@/lib/fonts";

/**
 * Document operations. Every one runs inside the caller's `change(...)` transaction (origin
 * LOCAL), so each is a single undo step and a single autosave update.
 */

type Roots = ReturnType<typeof roots>;

export function sectionIndex(r: Roots, id: string): number {
  return r.sections.toArray().findIndex((m) => m.get("id") === id);
}

export function propsMap(r: Roots, id: string): Y.Map<unknown> | undefined {
  const i = sectionIndex(r, id);
  return i < 0 ? undefined : (r.sections.get(i).get("props") as Y.Map<unknown>);
}

export function insertSection(r: Roots, section: SectionJson, index: number): void {
  r.sections.insert(Math.max(0, Math.min(index, r.sections.length)), [toY(section as unknown as Json) as Y.Map<unknown>]);
}

export function deleteSection(r: Roots, id: string): void {
  const i = sectionIndex(r, id);
  if (i >= 0) r.sections.delete(i, 1);
}

export function duplicateSection(r: Roots, id: string): string | null {
  const i = sectionIndex(r, id);
  if (i < 0) return null;
  const copy = withFreshIds(r.sections.get(i).toJSON() as SectionJson);
  insertSection(r, copy, i + 1);
  return copy.id;
}

/** Y.Array has no move: delete and re-insert a copy (ids are kept, so selection follows). */
export function moveSection(r: Roots, from: number, to: number): void {
  if (from === to || from < 0 || to < 0 || from >= r.sections.length || to >= r.sections.length) return;
  const json = r.sections.get(from).toJSON() as SectionJson;
  r.sections.delete(from, 1);
  insertSection(r, json, to);
}

export function setVariant(r: Roots, id: string, variant: string): void {
  const i = sectionIndex(r, id);
  if (i >= 0) r.sections.get(i).set("variant", variant);
}

/** Set any prop by path: `["headline"]`, `["cta", "href"]`, `["items", 2, "title"]`. */
export function setProp(r: Roots, id: string, path: Path, value: Json): void {
  const props = propsMap(r, id);
  if (!props) return;
  const parent = path.length > 1 ? getAt(props, path.slice(0, -1)) : props;
  const key = path[path.length - 1];
  if (parent instanceof Y.Map) setField(parent, String(key), value);
}

export function listOf(r: Roots, id: string, path: Path): Y.Array<Y.Map<unknown>> | null {
  const props = propsMap(r, id);
  const arr = props ? getAt(props, path) : undefined;
  return arr instanceof Y.Array ? (arr as Y.Array<Y.Map<unknown>>) : null;
}

export function addItem(r: Roots, id: string, path: Path, item: Record<string, Json>): void {
  listOf(r, id, path)?.push([toY(item) as Y.Map<unknown>]);
}

export function removeItem(r: Roots, id: string, path: Path, index: number): void {
  const arr = listOf(r, id, path);
  if (arr && index >= 0 && index < arr.length) arr.delete(index, 1);
}

export function moveItem(r: Roots, id: string, path: Path, from: number, to: number): void {
  const arr = listOf(r, id, path);
  if (!arr || to < 0 || to >= arr.length || from === to) return;
  const json = arr.get(from).toJSON() as Json;
  arr.delete(from, 1);
  arr.insert(to, [toY(json) as Y.Map<unknown>]);
}

/** Change a section's own design; `undefined` puts a setting back on Auto. */
export function setDesign(r: Roots, id: string, values: Record<string, Json | undefined>): void {
  const props = propsMap(r, id);
  if (!props) return;
  let design = props.get("design");
  if (!(design instanceof Y.Map)) {
    design = new Y.Map();
    props.set("design", design);
  }
  const map = design as Y.Map<unknown>;
  for (const [k, v] of Object.entries(values)) {
    if (v === undefined) map.delete(k);
    else map.set(k, toY(v, k));
  }
  if (map.size === 0) props.delete("design");
}

/** Everything back on Auto, or the whole look of another section. */
export function replaceDesign(r: Roots, id: string, design?: Record<string, Json>): void {
  const props = propsMap(r, id);
  if (!props) return;
  if (design) props.set("design", toY(design));
  else props.delete("design");
}

// --- saved styles (sections/looks.ts) -----------------------------------------------------------

const styleAt = (r: Roots, id: string) => r.styles.toArray().findIndex((m) => m.get("id") === id);

export function addStyle(r: Roots, style: SavedStyle): void {
  r.styles.push([toY(style as unknown as Json) as Y.Map<unknown>]);
}

/** Its look becomes another section's; its name and id stay. */
export function setStyleLook(r: Roots, id: string, look: { tone?: string; design: Record<string, Json> }): void {
  const i = styleAt(r, id);
  if (i < 0) return;
  const style = r.styles.get(i);
  style.set("design", toY(look.design));
  if (look.tone) style.set("tone", look.tone);
  else style.delete("tone");
}

/** A whole new name each time: two people renaming at once must not end up with both, run together. */
export function renameStyle(r: Roots, id: string, name: string): void {
  const i = styleAt(r, id);
  if (i >= 0) r.styles.get(i).set("name", new Y.Text(name));
}

export function removeStyle(r: Roots, id: string): void {
  const i = styleAt(r, id);
  if (i >= 0) r.styles.delete(i, 1);
}

/** Put a worked-out look on a section. */
export function wearLook(r: Roots, id: string, look: { tone: string; design: Record<string, Json> }): void {
  const props = propsMap(r, id);
  if (!props) return;
  setField(props, "tone", look.tone);
  replaceDesign(r, id, Object.keys(look.design).length ? look.design : undefined);
}

export type ThemeKey = "palette" | "fonts" | "radius" | "accent" | "background" | TextKey;

/** An empty value is Auto: the key goes, so the theme is as if it was never set. */
export function setTheme(r: Roots, key: ThemeKey, value: string): void {
  let theme = r.site.get("theme");
  if (!(theme instanceof Y.Map)) {
    theme = new Y.Map();
    r.site.set("theme", theme);
  }
  if (value) (theme as Y.Map<unknown>).set(key, value);
  else (theme as Y.Map<unknown>).delete(key);
}

export function setSeo(r: Roots, seo: { title: string; description: string; og_image: string }): void {
  let map = r.site.get("seo");
  if (!(map instanceof Y.Map)) {
    map = new Y.Map();
    r.site.set("seo", map);
  }
  const m = map as Y.Map<unknown>;
  setField(m, "title", seo.title);
  setField(m, "description", seo.description);
  setField(m, "og_image", seo.og_image);
}

/**
 * Restore a version (L5): the whole document becomes `content`, as one local transaction, so it
 * syncs to every open editor and one undo brings back what was there.
 */
export function replaceContent(r: Roots, content: SiteContent): void {
  const { styles, ...site } = content.site;
  for (const k of [...r.site.keys()]) if (!(k in site)) r.site.delete(k);
  for (const [k, v] of Object.entries(site)) r.site.set(k, toY(v as Json, k));
  r.styles.delete(0, r.styles.length);
  if (styles?.length) r.styles.push(styles.map((s) => toY(s as unknown as Json) as Y.Map<unknown>));
  r.sections.delete(0, r.sections.length);
  r.sections.push(content.sections.map((sec) => toY(sec as unknown as Json) as Y.Map<unknown>));
}
