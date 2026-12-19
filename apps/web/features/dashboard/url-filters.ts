// URL state for the dashboard lead and task lists (client feedback round 4):
// every list keeps its filters, sort, tab and page in the query string, so
// opening a lead and coming back, reloading, or sharing the link restores
// exactly what was on screen. Pure and framework-free: the hook in
// `use-url-filters.ts` wires it to the URL.
//
// Rules shared by every list:
// - only values that differ from the list's defaults are written;
// - a value is validated when read, and anything malformed (a hand-edited or
//   stale link) falls back to the default instead of reaching a filter;
// - several values of one filter are comma-separated (`product=a,b`), at most
//   MAX_FILTER_VALUES of them, and "all" stands for an explicitly empty list
//   whose default is not empty (a specialist who cleared "My product").

/** The API's cap on values per repeatable filter (services/staff_analytics.MAX_FILTER_VALUES). */
export const MAX_FILTER_VALUES = 50;
const MAX_TEXT = 100;
const MAX_PAGE = 10_000;
/** Written for an emptied list whose default is not empty. */
export const EMPTY_LIST_VALUE = "all";

/** How one field is read from and written to its URL value. */
export type UrlCodec<T> = {
  /** The value, or undefined when the raw value is malformed (the default applies). */
  parse: (raw: string) => T | undefined;
  serialize: (value: T) => string;
  equals?: (a: T, b: T) => boolean;
};

/** Field name -> URL key and codec. */
export type UrlSchema<T> = { [K in keyof T]: { key: string; codec: UrlCodec<T[K]> } };

/** The raw URL values of a schema, by URL key (null: absent). */
export type UrlQuery = Record<string, string | null>;

/** Free text such as a search box: kept as typed, up to `max` characters. */
export function textCodec(max = MAX_TEXT): UrlCodec<string> {
  return { parse: (raw) => (raw.length <= max ? raw : undefined), serialize: (value) => value };
}

/** One of a fixed set of values. */
export function choiceCodec<const V extends string>(values: readonly V[]): UrlCodec<V> {
  const allowed = new Set<string>(values);
  return { parse: (raw) => (allowed.has(raw) ? (raw as V) : undefined), serialize: (value) => value };
}

/** Any value matching `pattern` (an id, a staff code). */
export function patternCodec(pattern: RegExp): UrlCodec<string> {
  return { parse: (raw) => (pattern.test(raw) ? raw : undefined), serialize: (value) => value };
}

/** A switch written as `marker` while on (`followUp=due`). */
export function flagCodec(marker = "1"): UrlCodec<boolean> {
  return { parse: (raw) => (raw === marker ? true : undefined), serialize: () => marker };
}

/** A yes / no / either filter written as `yes` or `no`. */
export const yesNoCodec = choiceCodec(["all", "yes", "no"] as const);

const ISO_DATE = /^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$/;

/** A calendar day, "YYYY-MM-DD". */
export const dateCodec: UrlCodec<string> = {
  parse: (raw) => {
    if (!ISO_DATE.test(raw) || raw.startsWith("0000-")) return undefined;
    // JavaScript can roll an impossible day into the next month.
    const day = new Date(raw);
    return !Number.isNaN(day.getTime()) && day.toISOString().slice(0, 10) === raw ? raw : undefined;
  },
  serialize: (value) => value,
};

/** A zero-based page index, written one-based (`page=2` is the second page). */
export const pageCodec: UrlCodec<number> = {
  parse: (raw) => {
    if (!/^\d{1,5}$/.test(raw)) return undefined;
    const page = Number(raw);
    return page >= 1 && page <= MAX_PAGE ? page - 1 : undefined;
  },
  serialize: (value) => String(value + 1),
};

function sameList(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && a.every((value, index) => value === b[index]);
}

/**
 * Several values matching `pattern`, comma-separated, de-duplicated and capped
 * at MAX_FILTER_VALUES. Invalid entries are dropped; when none is left the
 * default applies. "all" reads as an explicitly empty list.
 */
export function listCodec(pattern: RegExp, max = MAX_FILTER_VALUES): UrlCodec<string[]> {
  return {
    parse: (raw) => {
      if (raw === EMPTY_LIST_VALUE) return [];
      const values = [...new Set(raw.split(",").filter((value) => pattern.test(value)))].slice(0, max);
      return values.length > 0 ? values : undefined;
    },
    serialize: (values) => (values.length === 0 ? EMPTY_LIST_VALUE : values.slice(0, max).join(",")),
    equals: sameList,
  };
}

export const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
/** Staff codes such as `TC-LN7K9TARA` (same rule as the API's STAFF_CODE_PATTERN). */
export const STAFF_CODE_PATTERN = /^[A-Za-z0-9][A-Za-z0-9-]{0,39}$/;
/** Option values of the dashboard filters: ids, enum values, normalised names. */
export const FILTER_VALUE_PATTERN = /^[A-Za-z0-9_.:-]{1,80}$/;

export const uuidListCodec = listCodec(UUID_PATTERN);
export const staffCodeListCodec = listCodec(STAFF_CODE_PATTERN);

function same<T>(codec: UrlCodec<T>, a: T, b: T): boolean {
  return codec.equals ? codec.equals(a, b) : Object.is(a, b);
}

/** The values a URL describes, each falling back to its default when absent or malformed. */
export function filtersFromQuery<T>(schema: UrlSchema<T>, defaults: T, query: UrlQuery): T {
  const value = { ...defaults };
  for (const name of Object.keys(schema) as (keyof T)[]) {
    const { key, codec } = schema[name];
    const raw = query[key];
    if (raw === null || raw === undefined || raw === "") continue;
    const parsed = codec.parse(raw);
    if (parsed !== undefined) value[name] = parsed;
  }
  return value;
}

/** The URL values for `value`: null (left out of the URL) wherever the default applies. */
export function filtersToQuery<T>(schema: UrlSchema<T>, defaults: T, value: T): UrlQuery {
  const query: UrlQuery = {};
  for (const name of Object.keys(schema) as (keyof T)[]) {
    const { key, codec } = schema[name];
    query[key] = same(codec, value[name], defaults[name]) ? null : codec.serialize(value[name]);
  }
  return query;
}

/** `?q=home&page=2` for the non-null values ("" when every value is a default). */
export function queryString(query: UrlQuery): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) if (value !== null) params.set(key, value);
  const text = params.toString();
  return text ? `?${text}` : "";
}

/** The URL keys of a schema, e.g. to clear them all. */
export function schemaKeys<T>(schema: UrlSchema<T>): string[] {
  return (Object.keys(schema) as (keyof T)[]).map((name) => schema[name].key);
}

// ---------------------------------------------------------------------------
// Back links
// ---------------------------------------------------------------------------

/** The query parameter a detail page reads to return to the list it came from. */
export const BACK_PARAM = "back";
const MAX_BACK_LENGTH = 2000;
// Never resolves to a real host: only a same-origin path can keep it.
const INTERNAL_ORIGIN = "https://dashboard.internal.invalid";

/**
 * A safe "Back to list" target from a `?back=` value: an internal path that is
 * exactly one of `allowedPaths` (the list pages), with its query string kept.
 * Anything else (another origin, a protocol-relative or backslash path, a
 * script URL, control characters, an over-long value, another page) yields
 * `fallback`, so the link can never redirect off the dashboard.
 */
export function safeBackHref(
  raw: string | null | undefined,
  allowedPaths: readonly string[],
  fallback: string,
): string {
  if (!raw || raw.length > MAX_BACK_LENGTH) return fallback;
  if (!raw.startsWith("/") || raw.startsWith("//")) return fallback;
  // Backslashes and control characters are normalised by browsers in ways
  // that can turn a path into a host ("/\\evil.example").
  if (/[\\\u0000-\u001f\u007f]/.test(raw)) return fallback;
  let url: URL;
  try {
    url = new URL(raw, INTERNAL_ORIGIN);
  } catch {
    return fallback;
  }
  if (url.origin !== INTERNAL_ORIGIN || !allowedPaths.includes(url.pathname)) return fallback;
  return `${url.pathname}${url.search}`;
}

/** `/dashboard/leads/<id>?back=<the list's path and query>`. */
export function detailHref(detailPath: string, listPath: string, listSearch: string): string {
  const search = listSearch && !listSearch.startsWith("?") ? `?${listSearch}` : listSearch;
  if (!search) return detailPath;
  return `${detailPath}?${BACK_PARAM}=${encodeURIComponent(`${listPath}${search}`)}`;
}
