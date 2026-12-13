import { describe, expect, it, vi } from "vitest";
import nextConfig from "../../next.config";
import robots from "./robots";
import { metadata } from "./layout";

// next/font only runs under Next's compiler; the layout's metadata is all this file needs.
vi.mock("next/font/local", () => ({ default: () => ({ variable: "" }) }));

describe("crawlers stay out (2026-12-13)", () => {
  it("robots.txt disallows every user agent and names no sitemap", () => {
    expect(robots()).toEqual({ rules: { userAgent: "*", disallow: "/" } });
  });

  it("the root metadata says noindex, nofollow", () => {
    expect(metadata.robots).toEqual({ index: false, follow: false });
  });

  it("every page and file outside /api sends X-Robots-Tag", async () => {
    const rules = (await nextConfig.headers?.()) ?? [];
    const pages = rules.find((r) => r.source === "/((?!api/).*)");
    expect(pages?.headers).toContainEqual({ key: "X-Robots-Tag", value: "noindex, nofollow" });
  });
});
