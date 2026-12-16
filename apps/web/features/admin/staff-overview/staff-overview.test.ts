import { describe, expect, it } from "vitest";

import {
  OVERVIEW_SECTIONS,
  advanceLine,
  attendanceCodeLine,
  attendanceFacts,
  destinationText,
  hierarchyLines,
  leaveLine,
  overviewBack,
  overviewErrorCopy,
  overviewSubtitle,
  PAYROLL_ACCESS_COPY,
  PAYROLL_PARTIAL_COPY,
  payrollAccessNote,
  payrollGap,
  payslipRunHref,
  payslipStatus,
  profileFacts,
  salaryRows,
  staffOverviewHref,
  standingDeductions,
  statutoryFacts,
  teamLine,
  workText,
  type StaffOverview,
} from "./staff-overview";

const STAFF = "30000000-0000-4000-8000-000000000003";

function profile(overrides: Partial<StaffOverview["profile"]> = {}): StaffOverview["profile"] {
  return {
    staff_id: STAFF,
    user_id: "40000000-0000-4000-8000-000000000004",
    first_name: "Tara",
    last_name: "Rao",
    staff_code: "TC-1042",
    role: "telecaller",
    role_label: "Telecaller",
    designation: "Senior Telecaller",
    business_line: "loans",
    payroll_department: "loans",
    product_id: "50000000-0000-4000-8000-000000000005",
    product_label: "Home Loan",
    profile_status: "active",
    account_status: "active",
    mobile: "+919812345678",
    email: "tara@example.com",
    contact_hidden: false,
    date_of_joining: "2026-04-01",
    employment_end: null,
    account_created_at: "2026-03-28T10:00:00Z",
    last_login_at: null,
    ...overrides,
  };
}

function fact(facts: { label: string; value: string }[], label: string): string | undefined {
  return facts.find((row) => row.label === label)?.value;
}

describe("staff overview links", () => {
  it("opens /dashboard/staff/<id> and remembers the list it came from", () => {
    expect(staffOverviewHref(STAFF)).toBe(`/dashboard/staff/${STAFF}`);
    expect(staffOverviewHref(STAFF, "/dashboard/teams?view=staff")).toBe(
      `/dashboard/staff/${STAFF}?back=%2Fdashboard%2Fteams%3Fview%3Dstaff`,
    );
    expect(staffOverviewHref("a/b")).toBe("/dashboard/staff/a%2Fb");
  });

  it("goes back only to Users & staff or Teams", () => {
    expect(overviewBack("/dashboard/teams?view=staff")).toEqual({
      href: "/dashboard/teams?view=staff",
      label: "Teams",
    });
    expect(overviewBack(null)).toEqual({ href: "/dashboard/users", label: "Users & staff" });
    expect(overviewBack("https://evil.example/dashboard/teams").href).toBe("/dashboard/users");
    expect(overviewBack("/dashboard/payouts").href).toBe("/dashboard/users");
  });

  it("opens a payslip's payment run in its department", () => {
    expect(
      payslipRunHref({
        id: "1",
        run_id: "60000000-0000-4000-8000-000000000006",
        month: "2026-11-01",
        business_line: "real_estate",
        net_paise: 1,
        gross_paise: 1,
        deductions_paise: 0,
        status: "paid",
        issued_at: "2026-12-01T10:00:00Z",
      }),
    ).toBe("/dashboard/payment-runs?line=real_estate&run=60000000-0000-4000-8000-000000000006");
  });
});

describe("staff overview sections", () => {
  it("lists the nine sections in page order", () => {
    expect(OVERVIEW_SECTIONS.map((section) => section.title)).toEqual([
      "Profile",
      "Team & hierarchy",
      "Statutory",
      "Salary & bank",
      "Attendance this month",
      "Leave",
      "Advances",
      "Payslips",
      "Work",
    ]);
  });

  it("explains a refused and an unknown overview, and leaves other errors alone", () => {
    expect(overviewErrorCopy(403)?.title).toBe("Staff details are not part of your access");
    expect(overviewErrorCopy(404)?.title).toBe("Staff member not found");
    expect(overviewErrorCopy(500)).toBeNull();
    expect(overviewErrorCopy(null)).toBeNull();
  });
});

describe("profile", () => {
  it("names the role, code, department and product under the title", () => {
    expect(overviewSubtitle(profile())).toBe("Telecaller · TC-1042 · Loans · Home Loan");
    expect(overviewSubtitle(profile({ role_label: "Sub Admin", business_line: null, product_label: null }))).toBe(
      "Sub Admin · TC-1042 · All departments",
    );
  });

  it("shows contacts, or says they are hidden for a delegated Admin", () => {
    const facts = profileFacts(profile());
    expect(fact(facts, "Email")).toBe("tara@example.com");
    expect(fact(facts, "Mobile")).not.toBe("Removed");
    expect(fact(facts, "Payroll department")).toBe("Loans");
    expect(fact(facts, "Last signed in")).toBe("Never");
    const hidden = profileFacts(profile({ contact_hidden: true, mobile: null, email: null }));
    expect(fact(hidden, "Mobile")).toBe("Not shown for your access");
    expect(fact(hidden, "Email")).toBe("Not shown for your access");
    const off = profileFacts(profile({ payroll_department: null, designation: null, account_status: "soft_deleted", mobile: null }));
    expect(fact(off, "Payroll department")).toBe("Not on payroll");
    expect(fact(off, "Designation")).toBe("-");
    expect(fact(off, "Account status")).toBe("Deleted");
    expect(fact(off, "Mobile")).toBe("Removed");
  });
});

describe("team and hierarchy", () => {
  it("names each team's manager, or says the person runs it", () => {
    const team = { business_line: "loans" as const, name: "North callers", manager_staff_profile_uuid: "m1", manager_name: "Meera Rao" };
    expect(teamLine(team, STAFF)).toBe("North callers (Loans) · Meera Rao");
    expect(teamLine({ ...team, manager_staff_profile_uuid: STAFF }, STAFF)).toBe("Manages North callers (Loans)");
    expect(teamLine({ ...team, manager_name: null }, STAFF)).toBe("North callers (Loans) · No manager");
  });

  it("lists each department's chain nearest first", () => {
    expect(
      hierarchyLines({
        me: { name: "Tara Rao", role_label: "Telecaller", code: "TC-1042" },
        departments: [
          {
            department: "loans",
            team: "North callers",
            chain: [
              { relation: "Team Manager", name: "Meera Rao", role_label: "Sub Admin", code: "SA-1" },
              { relation: "Main Admin", name: "Asha Iyer", role_label: "Main Admin", code: "MA-1" },
            ],
            teams: [],
            agents: [],
          },
        ],
        sub_admins: [],
      }),
    ).toEqual([
      {
        department: "Loans",
        chain: ["Team Manager: Meera Rao (SA-1)", "Main Admin: Asha Iyer (MA-1)"],
        managed: [],
        agents: [],
      },
    ]);
    expect(hierarchyLines(null)).toEqual([]);
  });

  it("lists the teams a Sub Admin manages and the Agents they look after", () => {
    const person = { name: "Tara Rao", role_label: "Telecaller", code: "TC-1" };
    const [line] = hierarchyLines({
      me: { name: "Meera Rao", role_label: "Sub Admin", code: "SA-1" },
      departments: [
        {
          department: null,
          team: null,
          chain: [{ relation: "Main Admin", name: "Asha Iyer", role_label: "Main Admin", code: "MA-1" }],
          teams: [
            { name: "North callers", department: "loans", member_role: "telecaller", members: [person, { ...person, code: "TC-2" }] },
            { name: "Field", department: "loans", member_role: "employee", members: [person] },
          ],
          agents: [{ name: "Ravi Kumar", code: "AG-1" }],
        },
      ],
      sub_admins: [],
    });
    expect(line.department).toBe("All departments");
    expect(line.managed).toEqual(["North callers · 2 members", "Field · 1 member"]);
    expect(line.agents).toEqual(["Ravi Kumar (AG-1)"]);
  });
});

describe("statutory, salary and bank", () => {
  it("shows the masked PAN and only the last four Aadhaar digits", () => {
    const facts = statutoryFacts({
      staff_id: STAFF,
      name: "Tara Rao",
      staff_code: "TC-1042",
      pan_masked: "ABCDE****F",
      aadhaar_last_four: "0123",
      uan: "100200300400",
      pf_number: null,
      date_of_birth: null,
      gender: null,
      gender_label: "",
      work_location: null,
      updated_at: null,
      pan_encryption_available: true,
    });
    expect(fact(facts, "PAN")).toBe("ABCDE****F");
    expect(fact(facts, "Aadhaar")).toBe("XXXX XXXX 0123");
    expect(fact(facts, "PF number")).toBe("-");
    expect(fact(facts, "Gender")).toBe("-");
  });

  it("lists the components, the gross and only the deductions that are set", () => {
    const salary = {
      effective_from: "2026-11-01",
      business_line: "loans" as const,
      components: [
        { key: "Basic", label: "Basic", monthly_paise: 2_500_000 },
        { key: "house_rent_allowance", label: "House Rent Allowance", monthly_paise: 500_000 },
      ],
      monthly_gross_paise: 3_000_000,
      provident_fund_paise: 180_000,
      gratuity_paise: 0,
      professional_tax_paise: 0,
      esi_paise: 0,
      esi_bps: 0,
      tds_bps: 550,
      gst_bps: 0,
    };
    expect(salaryRows(salary).map((row) => row.label)).toEqual(["Basic", "House Rent Allowance", "Monthly gross"]);
    expect(fact(salaryRows(salary), "Monthly gross")).toMatch(/30,000/);
    expect(standingDeductions(salary).map((row) => `${row.label} ${row.value}`)).toEqual([
      expect.stringMatching(/^Provident Fund .*1,800/),
      "TDS 5.5%",
    ]);
  });

  it("describes the destination with the API's mask", () => {
    expect(destinationText({ business_line: "loans", method: "bank_account", hint: "HDFC ****6789", verified: true })).toBe(
      "Bank account · HDFC ****6789",
    );
    expect(destinationText({ business_line: "loans", method: "vpa", hint: "***@okhdfc", verified: false })).toBe(
      "UPI · ***@okhdfc",
    );
  });
});

describe("attendance, leave, advances, payslips and work", () => {
  it("summarises this month and each code that occurred", () => {
    const facts = attendanceFacts({
      month: "2026-12-01",
      business_line: "loans",
      working_days: 26,
      payable_days: 26,
      lop_days: 0.25,
      paid_days: 25.75,
      closed: false,
      issue: "",
      codes: [],
    });
    expect(fact(facts, "Working days")).toBe("26 days");
    expect(fact(facts, "Loss of pay")).toBe("0.25 days");
    expect(fact(facts, "Month status")).toBe("Open");
    expect(
      attendanceCodeLine({ code: "P", label: "Present", rule: "", dates: [], used: 12, unit: "occurrences", lop_units: 0 }),
    ).toBe("P · Present · 12 times");
    expect(
      attendanceCodeLine({ code: "LT", label: "Late login", rule: "", dates: [], used: 1, unit: "occurrences", lop_units: 1 }),
    ).toBe("LT · Late login · 1 time · 0.25 days loss of pay");
  });

  it("reads leave balances in days", () => {
    expect(leaveLine({ leave_type: "casual", allocated_units: 24, used_units: 4, paid: true })).toBe(
      "Casual leave · 10 of 12 days left",
    );
    expect(leaveLine({ leave_type: "lop", allocated_units: 0, used_units: 3, paid: false })).toBe(
      "Loss-of-pay leave · 1.5 days taken",
    );
    expect(
      leaveLine({ leave_type: "sick", allocated_units: 2, used_units: 0, paid: true, month: "2026-12-01" }),
    ).toBe("Sick leave · 1 of 1 day left (December 2026)");
  });

  it("marks open advances", () => {
    const advance = {
      id: "a",
      staff_id: STAFF,
      name: "Tara Rao",
      staff_code: "TC-1042",
      business_line: "loans" as const,
      amount_paise: 600_000,
      paid_month: "2026-12-01",
      recovery_start_month: "2027-01-01",
      installment_paise: 200_000,
      installments: 3,
      outstanding_paise: 600_000,
      recovered_paise: 0,
      status: "scheduled" as const,
      note: "Festival",
      created_by_name: "Asha Iyer",
      created_at: "2026-12-01T10:00:00Z",
    };
    const line = advanceLine(advance);
    expect(line.open).toBe(true);
    expect(line.status).toBe("Scheduled");
    expect(line.title).toMatch(/6,000 paid in December 2026/);
    expect(line.detail).toMatch(/3 × .*2,000 from January 2027/);
    expect(advanceLine({ ...advance, status: "recovered" }).open).toBe(false);
  });

  it("labels payslip transfers and open work", () => {
    expect(payslipStatus("zero_net")).toBe("No transfer (zero net)");
    expect(payslipStatus("paid")).toBe("Paid");
    expect(payslipStatus("something_new")).toBe("something new");
    expect(workText({ kind: "leads", total: 1, by_department: [{ business_line: "loans", count: 1 }] })).toBe(
      "1 open lead",
    );
    expect(
      workText({
        kind: "tasks",
        total: 3,
        by_department: [
          { business_line: "loans", count: 2 },
          { business_line: "real_estate", count: 1 },
        ],
      }),
    ).toBe("3 open tasks (Loans 2, Real Estate 1)");
  });
});

describe("payroll gaps", () => {
  it("explains why an Admin or an unenrolled person has no payroll sections", () => {
    expect(payrollGap(profile({ role: "admin", payroll_department: null }))).toBe(
      "Admins are not paid through staff payroll.",
    );
    expect(payrollGap(profile({ role: "employee", payroll_department: null }))).toBe(
      "Not enrolled in attendance and payroll yet.",
    );
    expect(payrollGap(profile())).toBeNull();
  });
});

describe("payroll access", () => {
  const overview = (hidden: StaffOverview["payroll_hidden_sections"]): StaffOverview => ({
    profile: profile(),
    payroll_hidden: Boolean(hidden?.length),
    payroll_hidden_sections: hidden,
  });

  it("explains only the payroll sections withheld from a delegated Admin", () => {
    const data = overview(["statutory", "payslips"]);
    expect(payrollAccessNote(data, "statutory")).toBe("You don't have payroll access.");
    expect(PAYROLL_ACCESS_COPY).toBe("You don't have payroll access.");
    expect(payrollAccessNote(data, "salary")).toBeNull();
    expect(payrollAccessNote(data, "payslips", true)).toBe(PAYROLL_PARTIAL_COPY);
    expect(PAYROLL_PARTIAL_COPY).toContain("some entries are hidden");
  });

  it("says nothing for an unrestricted Admin or an older response", () => {
    expect(payrollAccessNote(overview([]), "advances")).toBeNull();
    expect(payrollAccessNote(overview(undefined), "destination")).toBeNull();
  });
});
