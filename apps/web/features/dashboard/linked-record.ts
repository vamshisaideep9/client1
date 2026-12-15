"use client";

import * as React from "react";
import { parseAsString, useQueryState } from "nuqs";

import { UUID_PATTERN } from "./url-filters";

/**
 * Round 4 notification deep links: a list page opens one record's details
 * for `?lead=<id>`, `?task=<id>` or `?ticket=<id>` (built by the API's
 * `services/notification_links.py`). Only a canonical UUID is accepted, so
 * nothing else from the address bar reaches an API path; anything else is
 * ignored and the plain list shows.
 */
export function linkedRecordId(raw: string | null | undefined): string | null {
  return typeof raw === "string" && UUID_PATTERN.test(raw) ? raw.toLowerCase() : null;
}

/** Replace, not push: closing the record must not add a history entry. */
const LINKED_RECORD_OPTIONS = { history: "replace", scroll: false } as const;

/**
 * The record a link asked to open, and a way to forget it (on close) that
 * leaves the list's own filter parameters alone. The page still reads the
 * record through its role's own endpoint; the id is only a request.
 */
export function useLinkedRecord(param: "lead" | "task" | "ticket"): [string | null, () => void] {
  const [raw, setRaw] = useQueryState(param, parseAsString.withOptions(LINKED_RECORD_OPTIONS));
  const clear = React.useCallback(() => void setRaw(null), [setRaw]);
  return [linkedRecordId(raw), clear];
}
