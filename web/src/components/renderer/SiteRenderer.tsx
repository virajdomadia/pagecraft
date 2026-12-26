import type { CSSProperties, ReactNode } from "react";
import type { SectionJson, SiteContent } from "@/lib/doc/model";
import { faceCss, fontFaces, textTokens } from "@/lib/fonts";
import { fontVars, siteFontVariables } from "@/lib/site-fonts";
import { normaliseTheme, themeVars } from "@/lib/themes";
import { isBlank, withoutBlanks } from "@/sections/blank";
import { withEdges } from "@/sections/edges";
import { isSectionType, REGISTRY } from "@/sections/registry";
import type { EditApi } from "@/sections/ui";
import "@/sections/site.css";

/** The theme root: CSS variables + font classes. Shared by the canvas and the published page. */
export function ThemeRoot({
  theme,
  children,
  className = "",
  as: Tag = "div",
  style,
}: {
  theme: Record<string, unknown> | undefined;
  children: ReactNode;
  className?: string;
  as?: "div" | "main";
  style?: CSSProperties;
}) {
  const t = normaliseTheme(theme);
  return (
    <Tag
      className={`pc-site ${siteFontVariables} ${className}`}
      style={{ ...fontVars(t.fonts), ...themeVars(t), ...style } as CSSProperties}
      data-text={textTokens(t)}
    >
      {/* One <style> per file, hoisted to <head>: several sites on a dashboard share them. */}
      {fontFaces(t).map((f) => (
        <style key={f.file} href={`pc-font-${f.file}`} precedence="pc-fonts">
          {faceCss([f], "/fonts/")}
        </style>
      ))}
      {children}
    </Tag>
  );
}

export function SectionView({
  section,
  edit,
  priority,
}: {
  section: SectionJson;
  edit?: EditApi;
  priority?: boolean;
}) {
  if (!isSectionType(section.type)) return null;
  const { Component } = REGISTRY[section.type];
  return <Component id={section.id} variant={section.variant} props={section.props} edit={edit} priority={priority} />;
}

/** Greyed field names where the words will go: how a section nobody has filled in is pictured. */
const OUTLINE: EditApi = {
  text: ({ value, as: Tag, className, placeholder }) =>
    value ? (
      <Tag className={className}>{value}</Tag>
    ) : (
      <Tag className={className} style={{ opacity: 0.4 }}>
        {placeholder}
      </Tag>
    ),
};

/**
 * A whole site, plain (published pages, previews, dashboard cards). Sections nobody filled in
 * are left out, or pictured in outline where the owner is looking (`outline`).
 */
export function SiteRenderer({
  content,
  as = "main",
  className,
  children,
  outline = false,
}: {
  content: Pick<SiteContent, "site" | "sections">;
  as?: "div" | "main";
  className?: string;
  children?: ReactNode;
  outline?: boolean;
}) {
  const sections = withEdges(outline ? content.sections : withoutBlanks(content.sections));
  const firstVisual = sections.findIndex((s) => s.type === "hero");
  return (
    <ThemeRoot theme={content.site?.theme} as={as} className={className}>
      {sections.map((s, i) => (
        <SectionView key={s.id} section={s} edit={outline && isBlank(s) ? OUTLINE : undefined} priority={i === firstVisual} />
      ))}
      {children}
    </ThemeRoot>
  );
}
