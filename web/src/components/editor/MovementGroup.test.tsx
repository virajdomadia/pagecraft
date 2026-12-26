// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MovementGroup } from "@/components/editor/MovementGroup";
import type { SectionJson } from "@/lib/doc/model";
import { newSection } from "@/sections/registry";

let reduced = false;
beforeEach(() => {
  vi.useFakeTimers();
  reduced = false;
  vi.stubGlobal("matchMedia", () => ({ matches: reduced }));
  vi.stubGlobal("CSS", { escape: (s: string) => s });
  Element.prototype.scrollIntoView = vi.fn();
});
afterEach(() => {
  cleanup();
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const withDesign = (s: SectionJson, design?: Record<string, string>): SectionJson => ({ ...s, props: { ...s.props, ...(design ? { design } : {}) } });

function open(type: Parameters<typeof newSection>[0], design?: Record<string, string>) {
  const section = newSection(type);
  const canvas = document.createElement("div");
  canvas.innerHTML = `<div data-section-id="${section.id}"><section class="pc-sec"></section></div>`;
  document.body.append(canvas);
  const set = vi.fn();
  const view = render(<MovementGroup section={withDesign(section, design)} set={set} />);
  const el = canvas.querySelector(".pc-sec")!;
  return { set, el, redraw: (d?: Record<string, string>) => view.rerender(<MovementGroup section={withDesign(section, d)} set={set} />) };
}
const button = (name: string | RegExp) => screen.queryByRole("button", { name, hidden: true });

describe("the Movement group", () => {
  it("offers only what the section can do", () => {
    open("cta");
    expect(button("Slide up")).toBeTruthy();
    expect(button("One by one")).toBeNull();
    expect(button("Slow zoom")).toBeNull();
    expect(button(/Play/)).toBeNull();
  });

  it("plays an effect once when it is picked, and stores only the pick", () => {
    const { set, el, redraw } = open("features");
    fireEvent.click(button("Slide up")!);
    expect(set).toHaveBeenCalledExactlyOnceWith({ moveIn: "up" });
    redraw({ moveIn: "up" });
    expect(el.getAttribute("data-pc-play")).toBe("in");
    act(() => void vi.runAllTimers());
    expect(el.hasAttribute("data-pc-play")).toBe(false);
    redraw({ moveIn: "zoom" }); // a teammate's change
    expect(el.hasAttribute("data-pc-play")).toBe(false);
    expect(set).toHaveBeenCalledTimes(1);
  });

  it("Play runs each part in turn", () => {
    const { el } = open("features", { moveIn: "each", moveHover: "lift" });
    fireEvent.click(button(/Play/)!);
    expect(el.getAttribute("data-pc-play")).toBe("in");
    act(() => void vi.advanceTimersByTime(2900));
    expect(el.getAttribute("data-pc-play")).toBe("hover");
  });

  it("says why nothing plays when the computer reduces movement", () => {
    reduced = true;
    const { el } = open("features", { moveIn: "up" });
    fireEvent.click(button(/Play/)!);
    expect(el.hasAttribute("data-pc-play")).toBe(false);
    expect(screen.getByRole("status", { hidden: true }).textContent).toMatch(/reduce movement/);
  });
});
