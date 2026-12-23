import { image, link, text } from "@/sections/fields";
import type { SectionDef } from "@/sections/types";
import { Btn, type Common, has, type ImageValue, Img, type Link, Section, type SectionProps, Txt } from "@/sections/ui";

type BannerProps = Common & {
  size: "small" | "medium" | "large" | "full";
  eyebrow: string;
  heading: string;
  body: string;
  image: ImageValue;
  cta: Link;
};

/** Styles with no photo: the brand colour is the picture. */
const PLAIN = new Set(["colour", "gradient", "strip"]);

/** An edge-to-edge band. The layout is its style; `size` is how tall it stands. */
function Banner({ props, variant, edit, priority }: SectionProps<BannerProps>) {
  const words = has(edit, props.eyebrow, props.heading, props.body, props.cta?.label);
  return (
    // The style decides a banner's colours, so the section's own background setting stays out of it.
    <Section common={{ ...props, tone: "default" }} type="banner" variant={variant} className={`pc-banner--${props.size}`}>
      {!PLAIN.has(variant) && (
        <div className="pc-banner__media">
          <Img image={props.image} edit={edit} sizes={variant.startsWith("half") ? "(min-width: 760px) 50vw, 100vw" : "100vw"} priority={priority} />
        </div>
      )}
      {words && (
        <div className="pc-wrap pc-banner__wrap">
          <div className="pc-banner__copy">
            <Txt edit={edit} path={["eyebrow"]} value={props.eyebrow} as="p" className="pc-eyebrow" placeholder="Small line above" />
            <Txt edit={edit} path={["heading"]} value={props.heading} as="h2" className="pc-h2 pc-banner__title" placeholder="Banner heading" />
            <Txt edit={edit} path={["body"]} value={props.body} as="p" className="pc-lead" multiline placeholder="A sentence or two" />
            <Btn link={props.cta} edit={edit} path={["cta"]} className="pc-banner__cta" />
          </div>
        </div>
      )}
    </Section>
  );
}

export const banner: SectionDef = {
  type: "banner",
  label: "Banner",
  description: "An edge-to-edge band: a photo or your colour, any height",
  variants: [
    { key: "center", label: "Photo, centred", thumb: [[0, 0, 120, 72, "img"], [28, 24, 64, 9, "head"], [38, 38, 44, 5], [48, 48, 24, 8, "btn"]] },
    { key: "left", label: "Photo, left", thumb: [[0, 0, 120, 72, "img"], [10, 22, 56, 9, "head"], [10, 36, 42, 5], [10, 47, 24, 8, "btn"]] },
    { key: "bottom", label: "Photo, bottom", thumb: [[0, 0, 120, 72, "img"], [10, 44, 60, 9, "head"], [10, 58, 44, 5], [86, 50, 24, 9, "btn"]] },
    { key: "box", label: "Text in a box", thumb: [[0, 0, 120, 72, "img"], [58, 12, 52, 48, "box"], [64, 20, 38, 8, "head"], [64, 34, 34, 5], [64, 45, 20, 8, "btn"]] },
    { key: "frame", label: "Thin frame", thumb: [[0, 0, 120, 72, "img"], [7, 7, 106, 58, "box"], [30, 26, 60, 9, "head"], [40, 41, 40, 5]] },
    { key: "half", label: "Half photo right", thumb: [[0, 0, 60, 72, "btn"], [60, 0, 60, 72, "img"], [8, 22, 40, 9, "box"], [8, 38, 32, 5]] },
    { key: "half-left", label: "Half photo left", thumb: [[0, 0, 60, 72, "img"], [60, 0, 60, 72, "btn"], [70, 22, 40, 9, "box"], [70, 38, 32, 5]] },
    { key: "slant", label: "Slanted", thumb: [[0, 10, 120, 52, "img"], [0, 8, 120, 1, "head"], [0, 63, 120, 1, "head"], [30, 28, 60, 9, "head"], [40, 43, 40, 5]] },
    { key: "colour", label: "Your colour", thumb: [[0, 0, 120, 72, "btn"], [28, 22, 64, 9, "box"], [38, 38, 44, 5], [46, 49, 28, 9, "box"]] },
    { key: "gradient", label: "Colour fade", thumb: [[0, 0, 40, 72, "btn"], [40, 0, 40, 72, "img"], [10, 24, 56, 9, "box"], [10, 40, 40, 5]] },
    { key: "strip", label: "One-line strip", thumb: [[0, 26, 120, 20, "btn"], [12, 33, 60, 5], [84, 31, 24, 9, "box"]] },
  ],
  fields: [
    {
      kind: "enum",
      key: "size",
      label: "Height",
      options: [
        { value: "small", label: "Small" },
        { value: "medium", label: "Medium" },
        { value: "large", label: "Large" },
        { value: "full", label: "Full" },
      ],
      display: "segmented",
    },
    text("eyebrow", "Small line above", 60),
    text("heading", "Heading", 90),
    text("body", "Text", 280, { multiline: true }),
    image("image", "Photo (styles with a photo)"),
    link("cta", "Button"),
  ],
  defaults: () => ({
    anchor: "",
    tone: "default",
    size: "medium",
    eyebrow: "",
    heading: "Say one big thing here.",
    body: "",
    image: { url: "", alt: "" },
    cta: { label: "", href: "" },
  }),
  Component: Banner,
};
