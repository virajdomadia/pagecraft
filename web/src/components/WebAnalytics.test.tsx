// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ path: "/", params: {} as Record<string, string> }));

vi.mock("next/navigation", () => ({ usePathname: () => nav.path, useParams: () => nav.params }));

const speed = vi.hoisted(() => vi.fn<(props: Record<string, unknown>) => null>(() => null));
vi.mock("@vercel/speed-insights/next", () => ({ SpeedInsights: speed }));
vi.mock("@vercel/analytics/next", () => ({ Analytics: () => null }));

import { WebAnalytics } from "@/components/WebAnalytics";

const show = (path: string, params: Record<string, string> = {}) => {
  Object.assign(nav, { path, params });
  render(createElement(WebAnalytics));
};

beforeEach(() => speed.mockClear());
afterEach(cleanup);

describe("Speed Insights", () => {
  it("sends a clean route on a 404, and full page loads only", () => {
    show("/invites/secret/typo");
    expect(speed.mock.calls[0][0]).toMatchObject({ route: "/invites/[token]/typo", softNavs: false });
  });

  it.each([
    ["/s/kaapi-corner", { slug: "kaapi-corner" }],
    ["/", { slug: "kaapi-corner" }],
    ["/", { host: "kaapicorner.in" }],
  ])("is left out of published sites (%s, %o)", (path, params) => {
    show(path, params);
    expect(speed).not.toHaveBeenCalled();
  });
});
