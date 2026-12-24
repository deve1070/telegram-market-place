"use client";

import { usePathname } from "next/navigation";
import { useEffect } from "react";

/**
 * Counts page views and taps on elements marked data-track="name", per day and ad source. The source comes from
 * ?src=tiktok on the first visit and is kept in a cookie for 30 days, so a help request is credited to its ad.
 * No visitor is identified: only daily totals are stored.
 */
function source(): string {
  const fromUrl = new URLSearchParams(location.search).get("src");
  if (fromUrl && /^[\w-]{1,40}$/.test(fromUrl)) {
    document.cookie = `src=${fromUrl}; path=/; max-age=${30 * 86400}; samesite=lax`;
    return fromUrl;
  }
  return document.cookie.match(/(?:^|; )src=([\w-]{1,40})/)?.[1] ?? "";
}

function send(path: string, kind: string) {
  const body = JSON.stringify({ path, kind, source: source() });
  if (!navigator.sendBeacon?.("/api/events", new Blob([body], { type: "application/json" }))) {
    fetch("/api/events", { method: "POST", body, headers: { "Content-Type": "application/json" }, keepalive: true }).catch(() => {});
  }
}

export default function Tracker() {
  const pathname = usePathname();
  useEffect(() => {
    if (pathname) send(pathname, "view");
  }, [pathname]);
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      const el = (e.target as Element | null)?.closest?.("[data-track]");
      if (el) send(location.pathname, el.getAttribute("data-track") ?? "click");
    };
    document.addEventListener("click", onClick);
    return () => document.removeEventListener("click", onClick);
  }, []);
  return null;
}
