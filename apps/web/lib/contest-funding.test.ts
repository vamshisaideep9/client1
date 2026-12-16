import { describe, expect, it } from "vitest";

import {
  buildContestDefinition,
  contestServerErrors,
  emptyContestForm,
  formFromContest,
  selfTeamChoices,
  shownContestFields,
  syncSelfTeams,
  validateContestForm,
  withFunding,
  type AuthoringTeam,
  type ContestFormState,
} from "./contest-form";
import { FUNDING_LABEL, fundingBadgeLabel, selfFundedNote } from "./contest-funding";

const TEAMS: AuthoringTeam[] = [
  { id: "t-loans-tc", name: "North callers", business_line: "loans", member_role: "telecaller" },
  { id: "t-loans-off", name: "North officers", business_line: "loans", member_role: "employee" },
  { id: "t-estate-tc", name: "Estate callers", business_line: "real_estate", member_role: "telecaller" },
];

function base(overrides: Partial<ContestFormState> = {}): ContestFormState {
  return {
    ...emptyContestForm("2030-01-01"),
    title: "Team lunch sprint",
    endsOn: "2030-01-14",
    prizeRupees: "10000",
    countAtLeast: "1",
    budgetCapRupees: "50000",
    ...overrides,
  };
}

function selfForm(overrides: Partial<ContestFormState> = {}): ContestFormState {
  return {
    ...withFunding(base({ audience: "team", teamMemberRole: "telecaller", metric: "calls_logged" }), "self", TEAMS),
    callsAtLeast: "20",
    memberItemPrize: { label: "Team lunch", details: "Friday", estimate: "" },
    memberMinimum: "10",
    ...overrides,
  };
}

describe("self-funded contest form (round 6)", () => {
  it("turns a contest into a team contest with item prizes and no money", () => {
    const next = withFunding(
      base({
        audience: "agent",
        prizeKind: "cash",
        managerItemPrize: { label: "Watch", details: "", estimate: "5000" },
        memberItemPrize: { label: "Lunch", details: "", estimate: "800" },
      }),
      "self",
      TEAMS,
    );
    expect(next).toMatchObject({
      funding: "self",
      audience: "team",
      prizeKind: "item",
      prizeRupees: "",
      managerPrizeRupees: "",
      memberPrizeRupees: "",
      budgetCapRupees: "",
      managerItemPrize: { label: "", details: "", estimate: "" },
      memberItemPrize: { label: "Lunch", estimate: "" },
      // The only Loans Telecaller team is chosen for the organiser.
      teamIds: ["t-loans-tc"],
    });
  });

  it("moves to a department and member role the organiser has a team for", () => {
    const next = withFunding(base({ businessLine: "loans", teamMemberRole: "telecaller" }), "self", [TEAMS[2]]);
    expect(next.businessLine).toBe("real_estate");
    expect(next.teamMemberRole).toBe("telecaller");
    expect(next.teamIds).toEqual(["t-estate-tc"]);
  });

  it("offers only the organiser's teams for the department and members", () => {
    expect(selfTeamChoices({ businessLine: "loans", teamMemberRole: "employee" }, TEAMS).map((t) => t.id)).toEqual([
      "t-loans-off",
    ]);
    const moved = syncSelfTeams({ ...selfForm(), teamMemberRole: "employee", teamIds: ["t-loans-tc"] }, TEAMS);
    expect(moved.teamIds).toEqual(["t-loans-off"]);
    // A company contest never carries teams.
    expect(syncSelfTeams({ ...base(), teamIds: ["t-loans-tc"] }, TEAMS).teamIds).toEqual([]);
    expect(withFunding(selfForm(), "company", TEAMS).teamIds).toEqual([]);
  });

  it("builds a definition the company never pays for", () => {
    const input = selfForm({ budgetCapRupees: "999", memberPrizeRupees: "500" });
    expect(validateContestForm(input)).toEqual({});
    const body = buildContestDefinition(input);
    expect(body).toMatchObject({
      funding: "self",
      team_ids: ["t-loans-tc"],
      audience: "team",
      team_member_role: "telecaller",
      prize_kind: "item",
      prize_paise: null,
      manager_prize_paise: null,
      member_prize_paise: null,
      budget_cap_paise: null,
      manager_item_prize: null,
      member_item_prize: { label: "Team lunch", details: "Friday", estimated_value_paise: null },
      member_min_contribution: 10,
    });
  });

  it("asks for teams and the member item under their inputs", () => {
    const errors = validateContestForm(selfForm({ teamIds: [], memberItemPrize: { label: "", details: "", estimate: "" } }));
    expect(errors.teamIds).toBe("Choose at least one of your teams.");
    expect(errors.memberItemPrize).toBe("Name the item each member wins, such as a team lunch.");
    expect(errors.managerItemPrize).toBeUndefined();
  });

  it("shows teams and the member item but no money inputs", () => {
    const shown = shownContestFields(selfForm(), { fundingChoice: true });
    for (const key of ["funding", "teamIds", "memberItemPrize", "memberMinimum", "callsAtLeast"] as const)
      expect(shown.has(key)).toBe(true);
    for (const key of ["prizeKind", "managerItemPrize", "managerPrizeRupees", "memberPrizeRupees", "budgetCapRupees", "prizeRupees"] as const)
      expect(shown.has(key)).toBe(false);
    expect(shownContestFields(selfForm()).has("funding")).toBe(false);
  });

  it("puts the server's funding issues under the team picker and the item", () => {
    const shown = shownContestFields(selfForm(), { fundingChoice: true });
    const { fieldErrors, unmapped } = contestServerErrors(
      [
        { field: "team_ids", message: "Choose teams you manage in this department for these members." },
        { field: "member_item_prize.estimated_value_paise", message: "Leave out the value." },
        { field: "budget_cap_paise", message: "A self-funded contest has no cash prize or budget cap." },
        { field: "funding", message: "Only the organiser can change who funds a contest." },
      ],
      { shown },
    );
    expect(fieldErrors).toEqual({
      teamIds: "Choose teams you manage in this department for these members.",
      memberItemPrize: "Leave out the value.",
      funding: "Only the organiser can change who funds a contest.",
    });
    expect(unmapped).toEqual(["A self-funded contest has no cash prize or budget cap."]);
  });

  it("round-trips a stored self-funded contest", () => {
    const definition = buildContestDefinition(selfForm());
    const restored = formFromContest({ ...definition, id: "c1", status: "draft", version: 1 } as never);
    expect(restored.funding).toBe("self");
    expect(restored.teamIds).toEqual(["t-loans-tc"]);
    expect(buildContestDefinition(restored)).toEqual(definition);
  });
});

describe("contest funding labels", () => {
  it("names the Team Manager who funds a self-funded contest", () => {
    expect(fundingBadgeLabel({ funding: "self", funded_by_name: "Asha Rao" })).toBe("Self-funded by Asha Rao");
    expect(fundingBadgeLabel({ funding: "self", funded_by_name: "  " })).toBe("Self-funded by their Team Manager");
    expect(fundingBadgeLabel({ funding: "company", funded_by_name: null })).toBeNull();
    expect(fundingBadgeLabel({})).toBeNull();
    expect(selfFundedNote({ funding: "self", funded_by_name: "Asha Rao" })).toMatch(/^Asha Rao gives these prizes\. The company pays nothing/);
    expect(selfFundedNote({ funding: "company" })).toBeNull();
    expect(FUNDING_LABEL).toEqual({ company: "Company funded", self: "Self funded by me" });
  });
});
