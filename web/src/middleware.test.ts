import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { config, middleware } from "./middleware";

const req = (url: string) => new NextRequest(url, { headers: { host: new URL(url).host } });

describe("/h/* (L3)", () => {
  it("404s on Pagecraft's own host and is rewritten on a custom domain", () => {
    expect(middleware(req("http://localhost:3000/h/kaapicorner.in")).status).toBe(404);
    const res = middleware(req("http://kaapicorner.in/"));
    expect(res.headers.get("x-middleware-rewrite")).toContain("/h/kaapicorner.in");
  });
});

describe("signed-out studio (no API call for a 401)", () => {
  it.each(["/sites", "/sites/new", "/upgrade"])("%s goes to sign-in", (path) => {
    const res = middleware(req(`http://localhost:3000${path}`));
    expect(res.status).toBe(307);
    expect(res.headers.get("location")).toBe(`http://localhost:3000/sign-in?next=${encodeURIComponent(path)}`);
  });

  it("leaves the landing page alone", () => {
    expect(middleware(req("http://localhost:3000/")).headers.get("location")).toBeNull();
  });
});

describe("matcher", () => {
  it("leaves Vercel's own paths (Web Analytics, Speed Insights) alone on every host", () => {
    const matcher = new RegExp(`^${config.matcher[0]}$`);
    expect(matcher.test("/_vercel/insights/script.js")).toBe(false);
    expect(matcher.test("/_vercel/speed-insights/script.js")).toBe(false);
    expect(matcher.test("/fonts/lora-400-700.woff2")).toBe(false); // a published site's font, on any host
    expect(matcher.test("/sites/new")).toBe(true);
  });
});
