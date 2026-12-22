import { describe, expect, it } from "vitest";
import { cleanPath, cleanUrl } from "@/lib/analytics";

const id = "0b8f6c1e-6c0f-4a53-9d3e-2f1f5a7c9b10";

describe("analytics URLs", () => {
  it.each([
    ["/invites/aB3_x-9Zq", "/invites/[token]"],
    ["/invites/aB3_x-9Zq/typo", "/invites/[token]/typo"],
    ["/invites/aB3%2Fx", "/invites/[token]"],
    [`/sites/${id}/edit`, "/sites/[id]/edit"],
    [`/sites/${id}/inbox`, "/sites/[id]/inbox"],
    [`/sites/${id}/settings`, "/sites/[id]/settings"],
    [`/sites/${id}`, "/sites/[id]"],
    ["/sites/newer", "/sites/[id]"],
  ])("redacts %s", (path, clean) => {
    expect(cleanPath(path)).toBe(clean);
  });

  it.each(["/", "/sites", "/sites/new", "/reset", "/verify", "/sign-in", "/s/kaapi-corner", "/s/sites"])("keeps %s", (path) => {
    expect(cleanPath(path)).toBe(path);
  });

  it.each([
    ["https://pagecraft.virajdomadia.com/reset#token=secret", "https://pagecraft.virajdomadia.com/reset"],
    ["https://pagecraft.virajdomadia.com/sign-in?next=%2Finvites%2Fsecret", "https://pagecraft.virajdomadia.com/sign-in"],
    [`https://pagecraft.virajdomadia.com/sites/${id}/edit?new=1#teammate=secret`, "https://pagecraft.virajdomadia.com/sites/[id]/edit"],
    ["https://pagecraft.virajdomadia.com/invites/secret?a=1", "https://pagecraft.virajdomadia.com/invites/[token]"],
    ["https://kaapicorner.in/?utm_source=x", "https://kaapicorner.in/"],
    ["/invites/secret?a=1#b", "/invites/[token]"],
  ])("cleans %s", (url, clean) => {
    expect(cleanUrl(url)).toBe(clean);
  });
});
