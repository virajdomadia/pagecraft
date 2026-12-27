import type { SectionJson } from "@/lib/doc/model";

/** Settings, not content: a card with only these set still has nothing to read or look at. */
const SETTINGS = new Set(["id", "anchor", "tone", "icon", "href", "alt", "featured", "size", "design", "edges"]);

function filled(value: unknown): boolean {
  if (typeof value === "string") return value.trim() !== "";
  if (Array.isArray(value)) return value.some(filled);
  if (value && typeof value === "object") return Object.entries(value).some(([k, v]) => !SETTINGS.has(k) && filled(v));
  return value === true; // the contact section's message form
}

export const isBlank = (section: SectionJson): boolean => !filled(section.props);

/**
 * What visitors get: a blank site starts with empty sections to fill in, so a section or list
 * item nobody filled is left out instead of showing as an empty box.
 */
export function withoutBlanks(sections: SectionJson[]): SectionJson[] {
  return sections.filter((s) => !isBlank(s)).map((s) => ({
    ...s,
    props: Object.fromEntries(Object.entries(s.props).map(([k, v]) => [k, Array.isArray(v) ? v.filter(filled) : v])),
  }));
}
