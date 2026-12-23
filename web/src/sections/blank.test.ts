import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import type { SectionJson } from "@/lib/doc/model";
import { isBlank, withoutBlanks } from "@/sections/blank";

const DIR = join(__dirname, "../../../api/app/seed/templates");
const sections = (file: string): SectionJson[] => JSON.parse(readFileSync(join(DIR, file), "utf8")).content.sections;

describe("blank sections", () => {
  it("a blank site shows visitors only its name until something is filled in", () => {
    expect(withoutBlanks(sections("blank.json")).map((s) => s.type)).toEqual(["nav", "footer"]);
  });

  it("filling one point shows that point and not its empty neighbours", () => {
    const all = sections("blank.json");
    const points = all.find((s) => s.type === "features")!;
    (points.props.items as { title: string }[])[1].title = "Open late";
    const shown = withoutBlanks(all).find((s) => s.type === "features")!;
    expect((shown.props.items as { title: string }[]).map((i) => i.title)).toEqual(["Open late"]);
  });

  it("a photo or the message form alone is enough to show a section", () => {
    const all = sections("blank.json");
    const contact = all.find((s) => s.type === "contact")!;
    contact.props.form = true;
    const gallery = all.find((s) => s.type === "gallery")!;
    (gallery.props.images as { url: string }[])[0].url = "/templates/cafe/hero.jpg";
    expect(isBlank(contact) || isBlank(gallery)).toBe(false);
  });

  it("changes nothing in the filled-in templates", () => {
    for (const file of readdirSync(DIR).filter((f) => f !== "blank.json")) {
      expect(withoutBlanks(sections(file)), file).toEqual(sections(file));
    }
  });
});
