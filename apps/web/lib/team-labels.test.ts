import { describe, expect, it } from "vitest";

import {
  departmentLabel,
  openWorkCount,
  openWorkSentence,
  productLabel,
  teamOptionLabel,
} from "./team-labels";

describe("team option label", () => {
  it("names the team and its manager", () => {
    expect(
      teamOptionLabel({ name: "North callers", manager: { first_name: "Meera", last_name: "Rao" } }),
    ).toBe("North callers · Meera Rao");
  });

  it("says when a team has no readable manager", () => {
    expect(teamOptionLabel({ name: "North callers", manager: null })).toBe(
      "North callers · No manager",
    );
    expect(teamOptionLabel({ name: "South", manager: { first_name: " ", last_name: "" } })).toBe(
      "South · No manager",
    );
    expect(teamOptionLabel({ name: "West" })).toBe("West · No manager");
  });
});

describe("department and product labels", () => {
  it("labels each department and platform staff", () => {
    expect(departmentLabel("loans")).toBe("Loans");
    expect(departmentLabel("real_estate")).toBe("Real Estate");
    expect(departmentLabel("both")).toBe("Loans and Real Estate");
    expect(departmentLabel(null)).toBe("All departments");
    expect(departmentLabel(undefined)).toBe("All departments");
  });

  it("shows the specialty, no product, or nothing for Real Estate and platform staff", () => {
    expect(
      productLabel({ business_line: "loans", loan_specialty_id: "p1", loan_specialty_label: "Home Loan" }),
    ).toBe("Home Loan");
    expect(productLabel({ business_line: "both", loan_specialty_id: "p1", loan_specialty_label: null })).toBe(
      "Unnamed product",
    );
    expect(productLabel({ business_line: "loans", loan_specialty_id: null })).toBe("No product");
    expect(productLabel({ business_line: "both" })).toBe("No product");
    expect(productLabel({ business_line: null })).toBeNull();
    expect(productLabel({ business_line: "real_estate", loan_specialty_id: null })).toBeNull();
  });
});

describe("open work that stays with a person", () => {
  it("counts open leads or open tasks", () => {
    expect(openWorkCount({ open_leads: 0 })).toBe("0 open leads");
    expect(openWorkCount({ open_leads: 1 })).toBe("1 open lead");
    expect(openWorkCount({ open_leads: 3, open_tasks: null })).toBe("3 open leads");
    expect(openWorkCount({ open_leads: null, open_tasks: 1 })).toBe("1 open task");
    expect(openWorkCount({ open_tasks: 4 })).toBe("4 open tasks");
    expect(openWorkCount({})).toBeNull();
    expect(openWorkCount({ open_leads: null, open_tasks: null })).toBeNull();
  });

  it("says the leads stay with them, singular and plural", () => {
    expect(openWorkSentence({ open_leads: 1 })).toBe("1 open lead stays with them.");
    expect(openWorkSentence({ open_leads: 3 })).toBe("3 open leads stay with them.");
    expect(openWorkSentence({ open_leads: 0 })).toBe("They have no open leads.");
    expect(openWorkSentence({ open_tasks: 1 })).toBe("1 open task stays with them.");
    expect(openWorkSentence({ open_tasks: 2 })).toBe("2 open tasks stay with them.");
    expect(openWorkSentence({ open_tasks: 0 })).toBe("They have no open tasks.");
    expect(openWorkSentence({})).toBeNull();
  });
});
