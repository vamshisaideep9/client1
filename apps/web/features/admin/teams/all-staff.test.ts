import { describe, expect, it } from "vitest";

import {
  DEFAULT_ALL_STAFF_FILTERS,
  allStaffFiltersActive,
  allStaffQuery,
  staffProfiles,
  teamLines,
  teamManagerOptions,
} from "./all-staff";

const NOW = "2026-12-15T09:00:00Z";

function person(id: string, first: string, last = "Rao") {
  return {
    staff_profile_uuid: id,
    first_name: first,
    last_name: last,
    staff_code: `SA-${id}`,
    status: "active",
    business_line: null,
  };
}

function team(id: string, manager: ReturnType<typeof person>, archived: string | null = null) {
  return {
    id,
    name: `Team ${id}`,
    business_line: "loans" as const,
    member_role: "telecaller" as const,
    manager,
    members: [],
    archived_at: archived,
    created_at: NOW,
    updated_at: NOW,
  };
}

describe("All staff query", () => {
  it("always asks for staff only and sends nothing for unset filters", () => {
    expect(allStaffQuery({ ...DEFAULT_ALL_STAFF_FILTERS, status: "all" }, 0, 25)).toEqual({
      limit: 25,
      offset: 0,
      staffOnly: true,
      search: undefined,
      status: undefined,
      role: undefined,
      department: undefined,
      productId: undefined,
      teamManager: undefined,
    });
  });

  it("maps every filter to its server parameter and pages by offset", () => {
    expect(
      allStaffQuery(
        {
          search: "  asha ",
          status: "active",
          role: "telecaller",
          department: "loans",
          product: "p-1",
          manager: "m-1",
        },
        2,
        25,
      ),
    ).toEqual({
      limit: 25,
      offset: 50,
      staffOnly: true,
      search: "asha",
      status: "active",
      role: "telecaller",
      department: "loans",
      productId: "p-1",
      teamManager: "m-1",
    });
  });

  it("treats the opening filters (active staff) as not filtered", () => {
    expect(allStaffFiltersActive(DEFAULT_ALL_STAFF_FILTERS)).toBe(false);
    expect(allStaffFiltersActive({ ...DEFAULT_ALL_STAFF_FILTERS, search: "   " })).toBe(false);
    expect(allStaffFiltersActive({ ...DEFAULT_ALL_STAFF_FILTERS, status: "all" })).toBe(true);
    expect(allStaffFiltersActive({ ...DEFAULT_ALL_STAFF_FILTERS, manager: "m-1" })).toBe(true);
    expect(allStaffFiltersActive({ ...DEFAULT_ALL_STAFF_FILTERS, search: "kiran" })).toBe(true);
  });
});

describe("team manager options", () => {
  it("lists each live team's manager once, by name", () => {
    const meera = person("m-1", "Meera");
    const arjun = person("m-2", "Arjun", "Shah");
    const gone = person("m-3", "Gone");
    expect(
      teamManagerOptions([team("1", meera), team("2", arjun), team("3", meera), team("4", gone, NOW)]),
    ).toEqual([
      { value: "m-2", label: "Arjun Shah" },
      { value: "m-1", label: "Meera Rao" },
    ]);
  });
});

describe("staff rows", () => {
  it("keeps staff profiles and drops an Agent profile", () => {
    const profiles = [
      { profile_uuid: "s", role: "telecaller" as const, code: "TC-1", business_line: "loans" as const },
      { profile_uuid: "a", role: "agent" as const, code: "AG-1", business_line: "loans" as const },
    ];
    expect(staffProfiles({ role_profiles: profiles }).map((p) => p.code)).toEqual(["TC-1"]);
  });

  it("names each team's manager, or says the person manages it", () => {
    expect(
      teamLines({
        profile_uuid: "tc",
        teams: [
          { business_line: "loans", name: "North callers", manager_staff_profile_uuid: "m-1", manager_name: "Meera Rao" },
          { business_line: "real_estate", name: "Site team", manager_staff_profile_uuid: "m-2", manager_name: null },
        ],
      }),
    ).toEqual(["North callers · Meera Rao", "Site team · No manager"]);
    expect(
      teamLines({
        profile_uuid: "m-1",
        teams: [{ business_line: "loans", name: "North callers", manager_staff_profile_uuid: "m-1", manager_name: "Meera Rao" }],
      }),
    ).toEqual(["Manages North callers"]);
    expect(teamLines({ profile_uuid: "x", teams: [] })).toEqual([]);
  });
});
