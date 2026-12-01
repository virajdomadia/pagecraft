import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { middleware } from "./middleware";

const req = (url: string) => new NextRequest(url, { headers: { host: new URL(url).host } });

describe("/h/* (L3)", () => {
  it("404s on Pagecraft's own host and is rewritten on a custom domain", () => {
    expect(middleware(req("http://localhost:3000/h/kaapicorner.in")).status).toBe(404);
    const res = middleware(req("http://kaapicorner.in/"));
    expect(res.headers.get("x-middleware-rewrite")).toContain("/h/kaapicorner.in");
  });
});
