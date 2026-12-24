"use client";

import { useKeptForm } from "@/components/useKeptForm";
import { sendHelp, type HelpState } from "./actions";

type Texts = {
  name: string; contact: string; sells: string; city: string; send: string; sending: string;
  sent: string; failed: string; invalid: string; tooMany: string;
};

export default function HelpForm({ lang, t }: { lang: string; t: Texts }) {
  const { state, onSubmit, pending } = useKeptForm<HelpState>(sendHelp, { status: "idle" });
  if (state.status === "sent") return <p className="msg ok" role="status">{t.sent}</p>;
  const error = { invalid: t.invalid, failed: t.failed, tooMany: t.tooMany }[state.status as string];
  return (
    <form onSubmit={onSubmit} className="form">
      <input type="hidden" name="lang" value={lang} />
      <div className="hp" aria-hidden>
        <label>
          Website <input name="website" tabIndex={-1} autoComplete="off" />
        </label>
      </div>
      <div className="field">
        <label htmlFor="h-name">{t.name}</label>
        <input id="h-name" name="name" required maxLength={80} autoComplete="name" />
      </div>
      <div className="field">
        <label htmlFor="h-contact">{t.contact}</label>
        <input id="h-contact" name="contact" required minLength={3} maxLength={80} placeholder="@username / 09…" />
      </div>
      <div className="field">
        <label htmlFor="h-sells">{t.sells}</label>
        <input id="h-sells" name="sells" maxLength={200} />
      </div>
      <div className="field">
        <label htmlFor="h-city">{t.city}</label>
        <input id="h-city" name="city" maxLength={60} autoComplete="address-level2" />
      </div>
      {error && (
        <p className="msg bad" role="alert">
          {error}
        </p>
      )}
      <button className="btn" disabled={pending} data-track="help_send">
        {pending ? t.sending : t.send}
      </button>
    </form>
  );
}
