"use client";

import { startTransition, useActionState, type FormEvent } from "react";

/**
 * useActionState for a form that keeps what was typed when the action answers with an error. React clears a form
 * after a `<form action>` runs; submitting through onSubmit instead leaves the fields alone, so a refused guide or
 * help request does not lose its text.
 */
export function useKeptForm<S>(action: (prev: Awaited<S>, form: FormData) => Promise<S>, initial: Awaited<S>) {
  const [state, run, pending] = useActionState<S, FormData>(action, initial);
  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    startTransition(() => run(form));
  };
  return { state, onSubmit, pending };
}
