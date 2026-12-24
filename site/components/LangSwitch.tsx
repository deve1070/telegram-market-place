"use client";

import { usePathname } from "next/navigation";
import { switchPath, type Locale } from "@/lib/i18n";

/**
 * English / አማርኛ buttons that keep the visitor on the same page. Plain links (a full page load): each language is
 * its own root layout (app/[lang]), and a client-side switch between them would keep the old page on screen.
 */
export default function LangSwitch({ lang, label }: { lang: Locale; label: string }) {
  const pathname = usePathname() ?? "/";
  return (
    <div className="lang" role="group" aria-label={label}>
      <a href={switchPath(pathname, "en")} aria-current={lang === "en" ? "true" : undefined} hrefLang="en">
        EN
      </a>
      <a href={switchPath(pathname, "am")} aria-current={lang === "am" ? "true" : undefined} hrefLang="am">
        አማ
      </a>
    </div>
  );
}
