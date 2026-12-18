import { describe, expect, it } from "vitest";

import {
  DEFAULT_TELECALLER_LEAD_URL_STATE,
  TELECALLER_LEAD_URL_SCHEMA,
} from "@/features/telecaller/telecaller-lead-filters";

import { staffOptions } from "./lead-list-url";
import {
  MAX_FILTER_VALUES,
  dateCodec,
  detailHref,
  filtersFromQuery,
  filtersToQuery,
  flagCodec,
  listCodec,
  pageCodec,
  queryString,
  safeBackHref,
  textCodec,
  uuidListCodec,
  UUID_PATTERN,
  type UrlSchema,
} from "./url-filters";

const HOME = "11111111-1111-4111-8111-111111111111";
const CARD = "22222222-2222-4222-8222-222222222222";

type Demo = { q: string; ids: string[]; due: boolean; page: number; day: string };
const SCHEMA: UrlSchema<Demo> = {
  q: { key: "q", codec: textCodec(10) },
  ids: { key: "product", codec: uuidListCodec },
  due: { key: "followUp", codec: flagCodec("due") },
  page: { key: "page", codec: pageCodec },
  day: { key: "from", codec: dateCodec },
};
const DEFAULTS: Demo = { q: "", ids: [], due: false, page: 0, day: "" };

describe("URL filter codecs", () => {
  it("writes only values that differ from the defaults", () => {
    expect(filtersToQuery(SCHEMA, DEFAULTS, DEFAULTS)).toEqual({
      q: null,
      product: null,
      followUp: null,
      page: null,
      from: null,
    });
    const view = { q: "asha", ids: [HOME, CARD], due: true, page: 2, day: "2026-11-30" };
    const query = filtersToQuery(SCHEMA, DEFAULTS, view);
    expect(query).toEqual({ q: "asha", product: `${HOME},${CARD}`, followUp: "due", page: "3", from: "2026-11-30" });
    expect(filtersFromQuery(SCHEMA, DEFAULTS, query)).toEqual(view);
  });

  it("falls back to the default for anything malformed", () => {
    expect(
      filtersFromQuery(SCHEMA, DEFAULTS, {
        q: "far too long for ten",
        product: "home-loan,<script>",
        followUp: "yes",
        page: "-1",
        from: "2026-13-40",
      }),
    ).toEqual(DEFAULTS);
    expect(filtersFromQuery(SCHEMA, DEFAULTS, { page: "0" }).page).toBe(0);
    expect(filtersFromQuery(SCHEMA, DEFAULTS, { page: "99999999" }).page).toBe(0);
    expect(filtersFromQuery(SCHEMA, DEFAULTS, { page: "1e3" }).page).toBe(0);
  });

  it("keeps the valid values of a list, de-duplicated and capped", () => {
    expect(filtersFromQuery(SCHEMA, DEFAULTS, { product: `${HOME},nope,${HOME},${CARD}` }).ids).toEqual([HOME, CARD]);
    const many = Array.from({ length: 60 }, (_, index) => `C${index}`).join(",");
    expect(listCodec(/^C\d+$/).parse(many)).toHaveLength(MAX_FILTER_VALUES);
    expect(UUID_PATTERN.test(HOME)).toBe(true);
  });

  it("reads 'all' as a list cleared from a non-empty default", () => {
    const preset = { ...DEFAULTS, ids: [HOME] };
    expect(filtersFromQuery(SCHEMA, preset, {}).ids).toEqual([HOME]);
    expect(filtersToQuery(SCHEMA, preset, { ...preset, ids: [] }).product).toBe("all");
    expect(filtersFromQuery(SCHEMA, preset, { product: "all" }).ids).toEqual([]);
    expect(filtersToQuery(SCHEMA, preset, preset).product).toBeNull();
  });

  it("renders a query string from the written values only", () => {
    expect(queryString({ q: "a b", page: null })).toBe("?q=a+b");
    expect(queryString({ q: null })).toBe("");
  });
});

describe("Telecaller leads URL", () => {
  it("round-trips filters, sort and page, and keeps the home links", () => {
    const view = {
      ...DEFAULT_TELECALLER_LEAD_URL_STATE,
      search: "LD-42",
      status: "working",
      loanTypeIds: [HOME, CARD],
      resubmission: "yes" as const,
      expired: "no" as const,
      reassigned: "yes" as const,
      officerCodes: ["EM-LN7K9OLGA"],
      sortKey: "name" as const,
      sortDir: "desc" as const,
      page: 1,
    };
    const query = filtersToQuery(TELECALLER_LEAD_URL_SCHEMA, DEFAULT_TELECALLER_LEAD_URL_STATE, view);
    expect(query).toMatchObject({
      q: "LD-42",
      status: "working",
      product: `${HOME},${CARD}`,
      resubmitted: "yes",
      expired: "no",
      reassigned: "yes",
      officer: "EM-LN7K9OLGA",
      sort: "name",
      dir: "desc",
      page: "2",
    });
    expect(filtersFromQuery(TELECALLER_LEAD_URL_SCHEMA, DEFAULT_TELECALLER_LEAD_URL_STATE, query)).toEqual(view);
    // The home page's links: "View all follow-ups" and a product card.
    const home = filtersFromQuery(TELECALLER_LEAD_URL_SCHEMA, DEFAULT_TELECALLER_LEAD_URL_STATE, {
      followUp: "due",
      product: HOME,
    });
    expect([home.followUpDue, home.loanTypeIds]).toEqual([true, [HOME]]);
  });

  it("ignores unknown statuses, sorts and staff codes", () => {
    const view = filtersFromQuery(TELECALLER_LEAD_URL_SCHEMA, DEFAULT_TELECALLER_LEAD_URL_STATE, {
      status: "deleted",
      sort: "mobile",
      dir: "sideways",
      officer: "x' OR 1=1",
      expired: "maybe",
      loan: "approved-ish",
    });
    expect(view).toEqual(DEFAULT_TELECALLER_LEAD_URL_STATE);
  });
});

describe("staff options", () => {
  it("lists each staff code once, labelled with the name", () => {
    expect(
      staffOptions([
        { name: "Olga Field", staff_code: "EM-2" },
        null,
        { name: "Olga F.", staff_code: "EM-2" },
        { name: null, staff_code: "EM-1" },
      ]),
    ).toEqual([
      { value: "EM-1", label: "EM-1" },
      { value: "EM-2", label: "Olga Field · EM-2" },
    ]);
  });
});

describe("safeBackHref", () => {
  const LIST = ["/dashboard/leads"];
  const FALLBACK = "/dashboard/leads";

  it("keeps the list path with its query string", () => {
    expect(safeBackHref("/dashboard/leads?status=working&page=2", LIST, FALLBACK)).toBe(
      "/dashboard/leads?status=working&page=2",
    );
    expect(safeBackHref("/dashboard/leads", LIST, FALLBACK)).toBe("/dashboard/leads");
  });

  it.each([
    null,
    "",
    "https://evil.example/dashboard/leads",
    "//evil.example/dashboard/leads",
    "/\\evil.example",
    "\\\\evil.example",
    "javascript:alert(1)",
    "/dashboard/leads/../../admin",
    "/dashboard/leads/other",
    "/dashboard/leadsX",
    "/dashboard/leads\u0000",
    "/dashboard/leads\n//evil.example",
    "dashboard/leads",
    `/dashboard/leads?q=${"a".repeat(2100)}`,
  ])("refuses %j", (raw) => {
    expect(safeBackHref(raw, LIST, FALLBACK)).toBe(FALLBACK);
  });

  it("builds a detail link that carries the list view", () => {
    const href = detailHref("/dashboard/leads/abc", "/dashboard/leads", "?status=working&page=2");
    expect(href).toBe("/dashboard/leads/abc?back=%2Fdashboard%2Fleads%3Fstatus%3Dworking%26page%3D2");
    const back = new URL(href, "https://example.test").searchParams.get("back");
    expect(safeBackHref(back, LIST, FALLBACK)).toBe("/dashboard/leads?status=working&page=2");
    expect(detailHref("/dashboard/leads/abc", "/dashboard/leads", "")).toBe("/dashboard/leads/abc");
    expect(detailHref("/dashboard/tasks/abc", "/dashboard/tasks", "page=2")).toBe(
      "/dashboard/tasks/abc?back=%2Fdashboard%2Ftasks%3Fpage%3D2",
    );
  });
});
