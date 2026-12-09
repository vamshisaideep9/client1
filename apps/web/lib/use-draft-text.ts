"use client";

import { useCallback, useState } from "react";

/** Untouched fields follow the server. An edited field belongs to its open record. */
export function useDraftText(scope: string | undefined, saved: string) {
  const [draft, setDraft] = useState<{ scope: string; text: string }>();
  const value = draft && draft.scope === scope ? draft.text : saved;
  const change = (text: string) => setDraft(scope && text !== saved ? { scope, text } : undefined);
  const reset = useCallback(() => setDraft(undefined), []);
  return [value, change, reset] as const;
}
