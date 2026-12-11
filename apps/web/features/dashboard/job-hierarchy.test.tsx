import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { HierarchyView, type MyHierarchy } from "./job-hierarchy";

// Fictional people and codes only.
const main = { relation: "Main Admin", name: "Demo Founder", role_label: "Main Admin", designation: null, code: "MAIN-01" };
const branch = { relation: "Supervising Admin", name: "Demo Branch", role_label: "Admin", designation: "Regional Head", code: "ADM-02" };
const manager = { relation: "Team Manager", name: "Demo Manager", role_label: "Sub Admin", designation: null, code: "SUB-03" };
const caller = { name: "Demo Caller", role_label: "Telecaller", designation: "Senior Telecaller", code: "TEL-04" };

const telecaller: MyHierarchy = {
  me: caller,
  departments: [{ department: "loans", team: "Demo loans team", chain: [manager, branch, main], teams: [], agents: [] }],
  sub_admins: [],
};

function render(data: MyHierarchy) {
  return renderToStaticMarkup(<HierarchyView data={data} />);
}

describe("HierarchyView", () => {
  it("lists the chain from the Main Admin down to the caller, with every ID", () => {
    const html = render(telecaller);
    const order = ["Demo Founder", "Demo Branch", "Demo Manager", "Demo Caller"].map((name) => html.indexOf(name));
    expect(order.every((index) => index >= 0)).toBe(true);
    expect([...order].sort((a, b) => a - b)).toEqual(order);
    for (const code of ["MAIN-01", "ADM-02", "SUB-03", "TEL-04"]) expect(html).toContain(code);
    expect(html).toContain('<ol aria-label="Reporting chain in Loans, from the top">');
    expect(html.match(/<li/g)).toHaveLength(4);
    expect(html).toMatch(/<li[^>]*aria-current="true"[^>]*>.*?You.*?Demo Caller/);
    expect(html).toContain("Admin · Regional Head");
    expect(html).toContain("Demo loans team");
    // One department needs no heading, and an empty downline is not shown.
    expect(html).not.toContain("<h3");
    expect(html).not.toContain("Reports to you");
    expect(html).not.toContain("Sub Admins reporting to you");
  });

  it("shows teams, members and Agents that report to a Sub Admin, per department", () => {
    const html = render({
      me: { name: "Demo Manager", role_label: "Sub Admin", designation: null, code: "SUB-03" },
      departments: [
        {
          department: "loans",
          team: null,
          chain: [branch, main],
          teams: [{ name: "Demo loans team", department: "loans", member_role: "telecaller", members: [caller] }],
          agents: [{ name: "Demo Agent", code: "AG-05" }],
        },
        { department: "real_estate", team: null, chain: [branch, main], teams: [], agents: [] },
      ],
      sub_admins: [],
    });
    expect(html).toContain(">Loans</h3>");
    expect(html).toContain(">Real Estate</h3>");
    expect(html.match(/Reports to you/g)).toHaveLength(1);
    expect(html).toContain('aria-label="Demo loans team members"');
    expect(html).toContain("Telecallers");
    expect(html).toContain("TEL-04");
    expect(html).toContain('aria-label="Agents you manage in Loans"');
    expect(html).toContain("AG-05");
  });

  it("lists Sub Admins reporting to an Admin with their assignments", () => {
    const html = render({
      me: { name: "Demo Branch", role_label: "Admin", designation: null, code: "ADM-02" },
      departments: [{ department: null, team: null, chain: [main], teams: [], agents: [] }],
      sub_admins: [{ name: "Demo Manager", code: "SUB-03", designation: null, assignments: ["relationship_manager", "team_manager"] }],
    });
    expect(html).toContain('<ol aria-label="Reporting chain, from the top">');
    expect(html.indexOf("Demo Founder")).toBeLessThan(html.indexOf("Demo Branch"));
    expect(html).toContain("Sub Admins reporting to you");
    expect(html).toContain("Relationship Manager · Team Manager");
    expect(html).toContain("SUB-03");
  });
});
