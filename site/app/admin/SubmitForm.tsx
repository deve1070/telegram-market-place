"use client";

import type { ReactNode } from "react";
import { useKeptForm } from "@/components/useKeptForm";
import type { FormState } from "./actions";

/** A form whose server action can answer with an error shown above the button. */
export default function SubmitForm({
  action,
  children,
  button,
}: {
  action: (prev: FormState, form: FormData) => Promise<FormState>;
  children: ReactNode;
  button: string;
}) {
  const { state, onSubmit, pending } = useKeptForm(action, { error: null });
  return (
    <form onSubmit={onSubmit} className="form" style={{ maxWidth: 760 }}>
      {children}
      {state.error && (
        <p className="msg bad" role="alert">
          {state.error}
        </p>
      )}
      <button className="btn" disabled={pending}>
        {pending ? "Saving…" : button}
      </button>
    </form>
  );
}
