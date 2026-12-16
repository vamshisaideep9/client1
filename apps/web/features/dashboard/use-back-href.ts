"use client";

import { useSearchParams } from "next/navigation";

import { BACK_PARAM, safeBackHref } from "./url-filters";

/**
 * The detail page's "Back to list" target: the list view it was opened from
 * (`?back=`, validated by `safeBackHref` to be exactly `listPath` with its
 * query string), or `listPath` itself.
 */
export function useBackHref(listPath: string): string {
  const searchParams = useSearchParams();
  return safeBackHref(searchParams.get(BACK_PARAM), [listPath], listPath);
}
