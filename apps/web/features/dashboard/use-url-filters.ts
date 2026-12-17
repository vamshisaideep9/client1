"use client";

import * as React from "react";
import { parseAsString, useQueryStates, type Parser } from "nuqs";

import { filtersFromQuery, filtersToQuery, queryString, schemaKeys, type UrlQuery, type UrlSchema } from "./url-filters";

/**
 * Replace, not push: changing a filter must not add a history entry, so the
 * browser's Back leaves the list instead of stepping through filters. No
 * scroll jump on every keystroke in a search box.
 */
const URL_OPTIONS = { history: "replace", scroll: false } as const;

export type UrlFiltersUpdate<T> = Partial<T> | ((current: T) => Partial<T>);

/**
 * A list's filters, sort, tab and page, kept in the URL (see `url-filters.ts`).
 * `schema` should be a module constant and `defaults` memoised. Every update
 * that does not set `pageField` itself sends the list back to its first page,
 * so a filter or sort change never strands the reader on an empty page.
 * Also returns the view's own query string (`?q=…&page=2`, "" for the
 * defaults), which a row link hands to the detail page as its Back target.
 */
export function useUrlFilters<T>(
  schema: UrlSchema<T>,
  defaults: T,
  pageField?: keyof T,
): [T, (update: UrlFiltersUpdate<T>) => void, string] {
  const parsers = React.useMemo(
    () =>
      Object.fromEntries(schemaKeys(schema).map((key) => [key, parseAsString])) as Record<string, Parser<string>>,
    [schema],
  );
  const [raw, setRaw] = useQueryStates(parsers, URL_OPTIONS);
  const value = React.useMemo(() => filtersFromQuery(schema, defaults, raw as UrlQuery), [schema, defaults, raw]);

  const update = React.useCallback(
    (change: UrlFiltersUpdate<T>) => {
      void setRaw((old) => {
        const current = filtersFromQuery(schema, defaults, old as UrlQuery);
        const patch = typeof change === "function" ? change(current) : change;
        const next = { ...current, ...patch };
        if (pageField !== undefined && !(pageField in patch)) next[pageField] = defaults[pageField];
        return filtersToQuery(schema, defaults, next);
      });
    },
    [schema, defaults, pageField, setRaw],
  );

  const search = React.useMemo(() => queryString(filtersToQuery(schema, defaults, value)), [schema, defaults, value]);

  return [value, update, search];
}
