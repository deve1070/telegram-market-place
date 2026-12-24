"use client";

import { usePathname } from "next/navigation";

const TEXT = {
  en: { title: "Something went wrong", text: "Please try again in a moment.", retry: "Try again" },
  am: { title: "የሆነ ችግር ተፈጥሯል", text: "እባክዎ ትንሽ ቆይተው እንደገና ይሞክሩ።", retry: "እንደገና ይሞክሩ" },
};

export default function Error({ retry }: { error: unknown; retry: () => void }) {
  const t = (usePathname() ?? "").startsWith("/am") ? TEXT.am : TEXT.en;
  return (
    <section className="band center">
      <div className="wrap">
        <h1>{t.title}</h1>
        <p className="lead">{t.text}</p>
        <button className="btn" onClick={() => retry()}>
          {t.retry}
        </button>
      </div>
    </section>
  );
}
