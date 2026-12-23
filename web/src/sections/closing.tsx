import { newId } from "@/lib/doc/model";
import { href, image, link, text } from "@/sections/fields";
import type { SectionDef } from "@/sections/types";
import { Btn, type Common, has, Head, Icon, Img, type ImageValue, type Link, Section, type SectionProps, Txt } from "@/sections/ui";

// --- faq ----------------------------------------------------------------------------------------

type Faq = { id: string; question: string; answer: string };
type FaqProps = Common & { kicker: string; heading: string; items: Faq[] };

function FaqSection({ props, variant, edit }: SectionProps<FaqProps>) {
  const items = props.items ?? [];
  return (
    <Section common={props} type="faq" variant={variant}>
      <div className="pc-wrap pc-faq__wrap">
        <Head edit={edit} kicker={props.kicker} heading={props.heading} center={variant === "centered"} />
        {["accordion", "boxes", "centered"].includes(variant) && !edit ? (
          <div className="pc-faq__list">
            {items.map((q) => (
              <details key={q.id} className="pc-faq__item">
                <summary>
                  <span>{q.question}</span>
                </summary>
                <p className="pc-body">{q.answer}</p>
              </details>
            ))}
          </div>
        ) : (
          <dl className="pc-faq__list">
            {items.map((q, i) => (
              <div key={q.id} className="pc-faq__item pc-faq__item--open">
                <Txt edit={edit} path={["items", i, "question"]} value={q.question} as="dt" className="pc-h3" placeholder="Question" />
                <Txt edit={edit} path={["items", i, "answer"]} value={q.answer} as="dd" className="pc-body" multiline placeholder="Answer" />
              </div>
            ))}
          </dl>
        )}
      </div>
    </Section>
  );
}

const faqItem = () => ({ id: newId("i"), question: "A question people ask before they buy?", answer: "A clear, friendly answer in two or three sentences." });

export const faq: SectionDef = {
  type: "faq",
  label: "FAQ",
  description: "Answers to the questions people ask before they buy",
  variants: [
    { key: "accordion", label: "Accordion", thumb: [[8, 6, 40, 8, "head"], [8, 22, 104, 10, "box"], [8, 36, 104, 10, "box"], [8, 50, 104, 10, "box"]] },
    { key: "two-column", label: "Two columns", thumb: [[8, 6, 40, 8, "head"], [8, 22, 48, 6, "head"], [8, 31, 48, 10], [64, 22, 48, 6, "head"], [64, 31, 48, 10], [8, 48, 48, 6, "head"], [64, 48, 48, 6, "head"]] },
    { key: "cards", label: "Cards", thumb: [[8, 6, 40, 8, "head"], [8, 20, 50, 22, "box"], [62, 20, 50, 22, "box"], [8, 46, 50, 22, "box"], [62, 46, 50, 22, "box"]] },
    { key: "boxes", label: "Tap to open boxes", thumb: [[8, 6, 40, 8, "head"], [8, 20, 104, 13, "box"], [98, 25, 6, 3, "btn"], [8, 37, 104, 13, "box"], [98, 42, 6, 3, "btn"], [8, 54, 104, 13, "box"], [98, 59, 6, 3, "btn"]] },
    { key: "centered", label: "Centred", thumb: [[36, 6, 48, 8, "head"], [22, 24, 76, 1, "head"], [22, 30, 56, 5], [22, 40, 76, 1, "head"], [22, 46, 56, 5], [22, 56, 76, 1, "head"], [22, 61, 56, 5]] },
    { key: "numbered", label: "Numbered", thumb: [[8, 6, 40, 8, "head"], [8, 23, 8, 8, "btn"], [22, 25, 84, 5], [8, 39, 8, 8, "btn"], [22, 41, 84, 5], [8, 55, 8, 8, "btn"], [22, 57, 84, 5]] },
    { key: "three", label: "Three columns", thumb: [[8, 6, 40, 8, "head"], [8, 24, 28, 6, "head"], [8, 34, 32, 20], [46, 24, 28, 6, "head"], [46, 34, 32, 20], [84, 24, 28, 6, "head"], [84, 34, 32, 20]] },
  ],
  fields: [
    text("kicker", "Kicker", 40),
    text("heading", "Heading", 80),
    {
      kind: "list",
      key: "items",
      label: "Questions",
      max: 12,
      item: [text("question", "Question", 140), text("answer", "Answer", 600, { multiline: true })],
      itemLabel: (it) => String(it.question || "Question"),
      newItem: faqItem,
    },
  ],
  defaults: () => ({ anchor: "faq", tone: "default", kicker: "FAQ", heading: "Questions, answered", items: [faqItem(), faqItem(), faqItem()] }),
  Component: FaqSection,
};

// --- contact ------------------------------------------------------------------------------------

type ContactProps = Common & {
  kicker: string;
  heading: string;
  body: string;
  address: string;
  hours: string;
  phone: string;
  email: string;
  cta: Link;
  image: ImageValue;
  form?: boolean;
};

/**
 * The message form (v3 A2). Plain markup: the published page's SiteScript posts it to the
 * site's inbox; in the editor it is inert. `website` is a honeypot people never see.
 */
function ContactForm({ edit }: { edit: boolean }) {
  return (
    <form className="pc-form" data-pc-contact="" aria-labelledby="pc-form-title">
      <h3 id="pc-form-title" className="pc-form__title">
        Send a message
      </h3>
      <fieldset disabled={edit} className="pc-form__fields">
        <label className="pc-form__field">
          <span className="pc-contact__label">Your name</span>
          <input name="name" required maxLength={80} autoComplete="name" />
        </label>
        <label className="pc-form__field">
          <span className="pc-contact__label">Email</span>
          <input name="email" type="email" required maxLength={254} autoComplete="email" />
        </label>
        <label className="pc-form__field pc-form__wide">
          <span className="pc-contact__label">Message</span>
          <textarea name="message" required maxLength={2000} rows={4} />
        </label>
        <label className="pc-form__trap" aria-hidden="true">
          Leave this empty <input name="website" tabIndex={-1} autoComplete="off" />
        </label>
        <div className="pc-form__wide">
          <button type="submit" className="pc-btn pc-btn--solid">
            Send message
          </button>
        </div>
      </fieldset>
      <p className="pc-form__status" role="status" aria-live="polite" />
    </form>
  );
}

function Contact({ props, variant, edit }: SectionProps<ContactProps>) {
  const photo = variant === "split" || variant === "photo-left";
  const tel = props.phone ? `tel:${props.phone.replace(/[^+0-9]/g, "")}` : undefined;
  const block = (key: "address" | "hours" | "phone" | "email", label: string, icon: string, hrefValue?: string) =>
    has(edit, props[key]) && (
      <div className="pc-contact__item">
        <span className="pc-feature__icon">
          <Icon name={icon} />
        </span>
        <div>
          <p className="pc-contact__label">{label}</p>
          {hrefValue && !edit ? (
            <a href={hrefValue} className="pc-body pc-contact__value">
              {props[key]}
            </a>
          ) : (
            <Txt edit={edit} path={[key]} value={props[key]} as="p" className="pc-body pc-contact__value" multiline={key === "address" || key === "hours"} placeholder={label} />
          )}
        </div>
      </div>
    );
  const info = (
    <div className="pc-contact__info">
      <Head edit={edit} kicker={props.kicker} heading={props.heading} />
      <Txt edit={edit} path={["body"]} value={props.body} as="p" className="pc-intro" multiline placeholder="How to reach you" />
      <div className="pc-contact__grid">
        {block("address", "Address", "pin")}
        {block("hours", "Hours", "clock")}
        {block("phone", "Phone", "phone", tel)}
        {block("email", "Email", "check", props.email ? `mailto:${props.email}` : undefined)}
      </div>
      <Btn link={props.cta} edit={edit} path={["cta"]} />
      {props.form && <ContactForm edit={Boolean(edit)} />}
    </div>
  );
  return (
    <Section common={props} type="contact" variant={variant}>
      <div className={`pc-wrap ${photo ? "pc-contact__split" : ""}`}>
        {info}
        {photo && has(edit, props.image?.url) && (
          <Img image={props.image} edit={edit} sizes="(min-width: 900px) 45vw, 92vw" className="pc-contact__img" ratio="4 / 5" />
        )}
      </div>
    </Section>
  );
}

export const contact: SectionDef = {
  type: "contact",
  label: "Contact",
  description: "Address, hours, phone and a way to reach you",
  variants: [
    { key: "details", label: "Details", thumb: [[8, 6, 40, 8, "head"], [8, 22, 50, 18, "box"], [62, 22, 50, 18, "box"], [8, 44, 50, 18, "box"], [62, 44, 50, 18, "box"]] },
    { key: "split", label: "With photo", thumb: [[8, 8, 40, 8, "head"], [8, 22, 48, 5], [8, 32, 48, 5], [8, 42, 48, 5], [8, 54, 24, 10, "btn"], [66, 8, 46, 58, "img"]] },
    { key: "centered", label: "Centred", thumb: [[40, 6, 40, 8, "head"], [32, 20, 56, 5], [14, 34, 26, 16, "box"], [47, 34, 26, 16, "box"], [80, 34, 26, 16, "box"], [46, 57, 28, 10, "btn"]] },
    { key: "photo-left", label: "Photo left", thumb: [[8, 8, 46, 58, "img"], [64, 8, 40, 8, "head"], [64, 22, 48, 5], [64, 32, 48, 5], [64, 42, 48, 5], [64, 54, 24, 10, "btn"]] },
    { key: "boxes", label: "Boxes", thumb: [[8, 6, 40, 8, "head"], [8, 20, 50, 21, "box"], [62, 20, 50, 21, "box"], [8, 45, 50, 21, "box"], [62, 45, 50, 21, "box"]] },
    { key: "form-side", label: "Form beside", thumb: [[8, 10, 40, 8, "head"], [8, 26, 44, 5], [8, 36, 44, 5], [8, 46, 44, 5], [64, 8, 48, 58, "box"], [70, 16, 36, 7], [70, 28, 36, 7], [70, 50, 20, 9, "btn"]] },
    { key: "bar", label: "One row", thumb: [[8, 18, 32, 10, "head"], [46, 18, 1, 36, "head"], [52, 20, 26, 5], [84, 20, 26, 5], [52, 38, 26, 5], [84, 38, 26, 5]] },
  ],
  fields: [
    text("kicker", "Kicker", 40),
    text("heading", "Heading", 80),
    text("body", "Body", 240, { multiline: true }),
    text("address", "Address", 200, { multiline: true }),
    text("hours", "Hours", 200, { multiline: true }),
    text("phone", "Phone", 40),
    text("email", "Email", 80),
    link("cta", "Button"),
    image("image", "Photo (layouts with a photo)"),
    { kind: "bool", key: "form", label: "Show a message form (messages go to your inbox)" },
  ],
  defaults: () => ({
    anchor: "contact",
    tone: "surface",
    kicker: "Visit",
    heading: "Come and see us",
    body: "",
    address: "Street and number\nArea, Bengaluru 560001",
    hours: "Mon-Sat 9 am to 7 pm",
    phone: "+91 98450 00000",
    email: "hello@example.com",
    cta: { label: "Get directions", href: "https://www.openstreetmap.org/" },
    image: { url: "", alt: "" },
    form: true,
  }),
  Component: Contact,
};

// --- cta ----------------------------------------------------------------------------------------

type CtaProps = Common & { heading: string; body: string; cta: Link };

function Cta({ props, variant, edit }: SectionProps<CtaProps>) {
  return (
    <Section common={props} type="cta" variant={variant}>
      <div className="pc-wrap">
        <div className="pc-cta__box">
          <div>
            <Txt edit={edit} path={["heading"]} value={props.heading} as="h2" className="pc-h2" placeholder="Heading" />
            <Txt edit={edit} path={["body"]} value={props.body} as="p" className="pc-intro" multiline placeholder="One line of detail" />
          </div>
          <Btn link={props.cta} edit={edit} path={["cta"]} />
        </div>
      </div>
    </Section>
  );
}

export const cta: SectionDef = {
  type: "cta",
  label: "Call to action",
  description: "One clear ask: book, call, order",
  variants: [
    { key: "band", label: "Band", thumb: [[0, 16, 120, 40, "box"], [10, 26, 60, 10, "head"], [10, 40, 44, 5], [84, 28, 28, 14, "btn"]] },
    { key: "card", label: "Card", thumb: [[16, 10, 88, 52, "box"], [30, 20, 60, 10, "head"], [36, 34, 48, 5], [46, 44, 28, 10, "btn"]] },
    { key: "plain", label: "Big and centred", thumb: [[14, 14, 92, 14, "head"], [32, 34, 56, 5], [42, 46, 36, 12, "btn"]] },
    { key: "filled", label: "Colour card", thumb: [[8, 10, 104, 52, "btn"], [26, 20, 68, 10, "box"], [40, 44, 40, 10, "box"]] },
    { key: "outline", label: "Thick outline", thumb: [[8, 12, 104, 48, "box"], [10, 14, 100, 44, "box"], [18, 24, 50, 10, "head"], [18, 40, 40, 5], [80, 28, 24, 14, "btn"]] },
    { key: "left", label: "Big, left", thumb: [[8, 12, 84, 14, "head"], [8, 32, 56, 5], [8, 46, 32, 12, "btn"]] },
  ],
  fields: [text("heading", "Heading", 90), text("body", "Body", 200, { multiline: true }), link("cta", "Button")],
  defaults: () => ({ anchor: "", tone: "accent", heading: "Ready when you are.", body: "Tell people exactly what to do next.", cta: { label: "Book now", href: "#contact" } }),
  Component: Cta,
};

// --- footer -------------------------------------------------------------------------------------

type FooterLink = { id: string; label: string; href: string };
type FooterProps = Common & { brand: string; tagline: string; links: FooterLink[]; note: string };

function Footer({ props, variant, edit }: SectionProps<FooterProps>) {
  const links = props.links ?? [];
  return (
    <Section common={props} type="footer" variant={variant}>
      <footer className="pc-wrap pc-footer__grid">
        <div className="pc-footer__brand">
          <Txt edit={edit} path={["brand"]} value={props.brand} as="p" className="pc-brand" placeholder="Brand" />
          <Txt edit={edit} path={["tagline"]} value={props.tagline} as="p" className="pc-body" placeholder="A line about you" />
        </div>
        {links.length > 0 && (
          <ul className="pc-footer__links">
            {links.map((l, i) => {
              const external = /^https?:\/\//.test(l.href);
              return (
                <li key={l.id}>
                  <a href={l.href || "#"} {...(external ? { target: "_blank", rel: "noopener" } : {})}>
                    <Txt edit={edit} path={["links", i, "label"]} value={l.label} placeholder="Link" />
                  </a>
                </li>
              );
            })}
          </ul>
        )}
        <Txt edit={edit} path={["note"]} value={props.note} as="p" className="pc-footer__note" placeholder="© 2026" />
      </footer>
    </Section>
  );
}

export const footer: SectionDef = {
  type: "footer",
  label: "Footer",
  description: "Your name, links and the small print",
  variants: [
    { key: "simple", label: "Simple", thumb: [[8, 26, 30, 8, "head"], [8, 38, 44, 5], [70, 28, 14, 5], [88, 28, 14, 5], [8, 56, 30, 4]] },
    { key: "columns", label: "Columns", thumb: [[8, 14, 30, 8, "head"], [8, 26, 40, 5], [64, 14, 20, 5], [64, 24, 20, 5], [64, 34, 20, 5], [8, 58, 104, 1, "box"]] },
    { key: "centered", label: "Centred", thumb: [[40, 14, 40, 8, "head"], [34, 27, 52, 5], [28, 40, 18, 5], [51, 40, 18, 5], [74, 40, 18, 5], [44, 56, 32, 4]] },
    { key: "big", label: "Big name", thumb: [[8, 12, 104, 28, "head"], [8, 48, 40, 5], [80, 48, 14, 5], [98, 48, 14, 5], [8, 60, 30, 4]] },
    { key: "bar", label: "One line", thumb: [[8, 33, 24, 8, "head"], [48, 35, 12, 5], [64, 35, 12, 5], [88, 35, 24, 4]] },
    { key: "bold", label: "Colour block", thumb: [[0, 10, 120, 62, "btn"], [10, 26, 34, 10, "box"], [70, 28, 14, 5], [90, 28, 14, 5]] },
  ],
  fields: [
    text("brand", "Brand", 40),
    text("tagline", "Tagline", 140),
    {
      kind: "list",
      key: "links",
      label: "Links",
      max: 8,
      item: [text("label", "Label", 32), href("href", "Goes to", "https://…, mailto: or tel:")],
      itemLabel: (it) => String(it.label || "Link"),
      newItem: () => ({ id: newId("i"), label: "Instagram", href: "https://www.instagram.com/" }),
    },
    text("note", "Small print", 120),
  ],
  defaults: () => ({
    anchor: "",
    tone: "default",
    brand: "Your business",
    tagline: "Where you are and what you do, in a line.",
    links: [{ id: newId("i"), label: "Instagram", href: "https://www.instagram.com/" }],
    note: `© ${new Date().getFullYear()}`,
  }),
  Component: Footer,
};
