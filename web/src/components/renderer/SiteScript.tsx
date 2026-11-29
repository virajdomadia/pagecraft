"use client";

import { useEffect } from "react";

/**
 * The published page's only script (04 §7): a gallery lightbox, closing the mobile menu after a
 * link is followed, the contact form (v3 A2) and one view beacon per page load (A3; the API
 * counts a visitor once a day). The nav menu and the FAQ are native <details>, so those work
 * without JavaScript. Renders nothing.
 */
export function SiteScript({ slug }: { slug: string }) {
  useEffect(() => {
    navigator.sendBeacon?.(`/api/public/sites/${slug}/views`);
  }, [slug]);

  useEffect(() => {
    const onSubmit = async (e: SubmitEvent) => {
      const form = (e.target as Element | null)?.closest<HTMLFormElement>("form[data-pc-contact]");
      if (!form) return;
      e.preventDefault();
      const status = form.querySelector(".pc-form__status");
      const fields = form.querySelector("fieldset");
      const say = (text: string) => status && (status.textContent = text);
      const body = Object.fromEntries(new FormData(form)) as Record<string, string>;
      fields?.setAttribute("disabled", "");
      say("Sending…");
      try {
        const res = await fetch(`/api/public/sites/${slug}/submissions`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        if (res.ok) {
          form.setAttribute("data-sent", "");
          say(`Thanks, ${body.name.split(" ")[0] || "friend"}. Your message was sent.`);
          status?.setAttribute("tabindex", "-1");
          return void (status as HTMLElement | null)?.focus(); // the fields are gone: keep focus here
        }
        const err = (await res.json().catch(() => null)) as { error?: { code?: string; message?: string } } | null;
        // Rate limits and "doesn't take messages" carry their own plain reason from the API.
        if (res.status === 429 || res.status === 404) say(err?.error?.message ? `${err.error.message}.` : "That didn't send. Try again later.");
        else if (res.status >= 500) say("Something went wrong on our side. Try again in a minute.");
        else say("That didn't send. Check the fields and try again.");
      } catch {
        say("You seem to be offline. Try again in a moment.");
      }
      fields?.removeAttribute("disabled");
    };
    document.addEventListener("submit", onSubmit);
    return () => document.removeEventListener("submit", onSubmit);
  }, [slug]);

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      const target = e.target as Element | null;
      const menuLink = target?.closest(".pc-nav__menu a");
      if (menuLink) menuLink.closest("details")?.removeAttribute("open");

      const anchor = target?.closest<HTMLAnchorElement>("a[data-pc-lightbox]");
      if (!anchor || e.metaKey || e.ctrlKey || e.shiftKey || typeof HTMLDialogElement === "undefined") return;
      e.preventDefault();
      const img = anchor.querySelector("img");
      const dialog = document.createElement("dialog");
      dialog.className = "pc-lightbox";
      dialog.setAttribute("aria-label", img?.alt || "Photo");
      const full = document.createElement("img");
      full.src = anchor.href;
      full.alt = img?.alt ?? "";
      const close = document.createElement("button");
      close.type = "button";
      close.textContent = "Close";
      close.addEventListener("click", () => dialog.close());
      dialog.append(full, close);
      dialog.addEventListener("close", () => {
        dialog.remove();
        anchor.focus();
      });
      dialog.addEventListener("click", (ev) => {
        if (ev.target === dialog) dialog.close();
      });
      anchor.closest(".pc-site")?.append(dialog);
      dialog.showModal();
      close.focus();
    };
    document.addEventListener("click", onClick);
    return () => document.removeEventListener("click", onClick);
  }, []);
  return null;
}
