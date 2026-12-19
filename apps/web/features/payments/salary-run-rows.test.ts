import { describe, expect, it } from "vitest";

import type { Candidate } from "./finance-client";
import {
  ANY,
  NO_PRODUCT,
  NO_SALARY_FILTERS,
  PLATFORM_DEPARTMENT,
  filterSalaryRows,
  salaryFilterOptions,
  salaryFiltersActive,
  salaryIdentity,
  salaryRowStatus,
  salaryViewSummary,
  sortSalaryRows,
} from "./salary-run-rows";

// Fictional payroll rows only.
function item(overrides: Partial<Candidate>): Candidate {
  return {
    key: "salary:demo",
    recipient_id: "demo",
    name: "Demo Person",
    amount_paise: 1_000_000,
    gross_paise: 1_000_000,
    staff_code: "DEMO-001",
    role: "employee",
    designation: "",
    department: "loans",
    product: null,
    issue: "",
    ...overrides,
  } as Candidate;
}

const officer = item({
  key: "salary:officer",
  name: "Meera Rao",
  staff_code: "EMP-0007",
  role: "employee",
  designation: "Senior Loan Officer",
  department: "loans",
  product: "Home Loan",
});
const caller = item({
  key: "salary:caller",
  name: "Arjun Das",
  staff_code: "TC-0002",
  role: "telecaller",
  department: "loans",
  product: null,
});
const dual = item({
  key: "salary:dual",
  name: "Kiran Shah",
  staff_code: "EMP-0010",
  role: "employee",
  department: "both",
  product: "Car Loan",
});
const estate = item({
  key: "salary:estate",
  name: "Leela Iyer",
  staff_code: "EMP-0021",
  role: "employee",
  department: "real_estate",
  product: null,
});
const subAdmin = item({
  key: "salary:sub",
  name: "Vikram Nair",
  staff_code: "SA-0001",
  role: "sub_admin",
  department: null,
  product: null,
});
const rows = [officer, caller, dual, estate, subAdmin];

describe("salary identity", () => {
  it("labels department, product and role as the Teams page does", () => {
    expect(salaryIdentity(officer)).toEqual({
      staffCode: "EMP-0007",
      department: "Loans",
      product: "Home Loan",
      role: "Officer",
      designation: "Senior Loan Officer",
    });
    expect(salaryIdentity(caller)).toMatchObject({ product: "No product", role: "Telecaller" });
    expect(salaryIdentity(dual)).toMatchObject({
      department: "Loans and Real Estate",
      product: "Car Loan",
    });
    // A product never applies to Real Estate or platform staff.
    expect(salaryIdentity(estate)).toMatchObject({ department: "Real Estate", product: null });
    expect(salaryIdentity(subAdmin)).toMatchObject({
      department: "All departments",
      product: null,
      role: "Sub Admin",
    });
  });

  it("copes with an item saved without identity", () => {
    const bare = { key: "salary:old", name: "Old Item", amount_paise: 0 } as Candidate;
    expect(salaryIdentity(bare)).toEqual({
      staffCode: "",
      department: "All departments",
      product: null,
      role: "",
      designation: "",
    });
  });
});

describe("salary filters", () => {
  it("offers only the departments, products and roles on the run", () => {
    const options = salaryFilterOptions(rows);
    expect(options.departments).toEqual([
      { value: "loans", label: "Loans" },
      { value: "real_estate", label: "Real Estate" },
      { value: PLATFORM_DEPARTMENT, label: "All departments (platform staff)" },
    ]);
    expect(options.products).toEqual([
      { value: "Car Loan", label: "Car Loan" },
      { value: "Home Loan", label: "Home Loan" },
      { value: NO_PRODUCT, label: "No product" },
    ]);
    expect(options.roles).toEqual([
      { value: "employee", label: "Officer" },
      { value: "sub_admin", label: "Sub Admin" },
      { value: "telecaller", label: "Telecaller" },
    ]);
    expect(salaryFilterOptions([estate]).products).toEqual([]);
  });

  it("matches every chosen filter together", () => {
    const names = (filters: Partial<typeof NO_SALARY_FILTERS>) =>
      filterSalaryRows(rows, { ...NO_SALARY_FILTERS, ...filters }).map((row) => row.name);
    expect(names({})).toHaveLength(5);
    // A dual-line person is in both departments, as in the All staff filter.
    expect(names({ department: "loans" })).toEqual(["Meera Rao", "Arjun Das", "Kiran Shah"]);
    expect(names({ department: "real_estate" })).toEqual(["Kiran Shah", "Leela Iyer"]);
    expect(names({ department: PLATFORM_DEPARTMENT })).toEqual(["Vikram Nair"]);
    expect(names({ product: "Car Loan" })).toEqual(["Kiran Shah"]);
    // "No product" is a Loans or dual-line person without one, never Real Estate.
    expect(names({ product: NO_PRODUCT })).toEqual(["Arjun Das"]);
    expect(names({ role: "telecaller", department: "real_estate" })).toEqual([]);
    expect(names({ role: "telecaller", product: "Home Loan" })).toEqual([]);
  });

  it("searches names and employee IDs, ignoring case and spaces", () => {
    const search = (text: string) =>
      filterSalaryRows(rows, { ...NO_SALARY_FILTERS, search: text }).map((row) => row.name);
    expect(search("  meera ")).toEqual(["Meera Rao"]);
    expect(search("emp-00")).toEqual(["Meera Rao", "Kiran Shah", "Leela Iyer"]);
    expect(search("sa-0001")).toEqual(["Vikram Nair"]);
    expect(search("nobody")).toEqual([]);
  });

  it("knows when any filter is on", () => {
    expect(salaryFiltersActive(NO_SALARY_FILTERS)).toBe(false);
    expect(salaryFiltersActive({ ...NO_SALARY_FILTERS, search: "   " })).toBe(false);
    expect(salaryFiltersActive({ ...NO_SALARY_FILTERS, search: "a" })).toBe(true);
    expect(salaryFiltersActive({ ...NO_SALARY_FILTERS, role: "telecaller" })).toBe(true);
    expect(salaryFiltersActive({ ...NO_SALARY_FILTERS, department: ANY })).toBe(false);
  });

  it("sorts by name, then employee ID", () => {
    const twin = item({ key: "salary:twin", name: "meera rao", staff_code: "EMP-0001" });
    expect(sortSalaryRows([...rows, twin]).map((row) => row.staff_code)).toEqual([
      "TC-0002",
      "EMP-0010",
      "EMP-0021",
      "EMP-0001",
      "EMP-0007",
      "SA-0001",
    ]);
  });
});

describe("salary row status", () => {
  const draft = { state: "draft", editable: false };
  it("follows the transfer once released", () => {
    expect(salaryRowStatus(item({ transfer_status: "processed" }), { state: "approved", editable: false })).toBe("Processed");
    expect(salaryRowStatus(item({ transfer_status: "queued_for_release" }), draft)).toBe("Queued for release");
    expect(salaryRowStatus(item({}), { state: "approved", editable: false })).toBe("Awaiting release");
    expect(salaryRowStatus(item({ amount_paise: 0 }), { state: "approved", editable: false })).toBe("Zero net");
  });

  it("says where a row stands before release", () => {
    expect(salaryRowStatus(item({ issue: "Verify a payment destination." }), draft)).toBe("Blocked");
    expect(salaryRowStatus(item({}), { state: "draft", editable: true }, true)).toBe("Selected");
    expect(salaryRowStatus(item({}), { state: "draft", editable: true })).toBe("Not selected");
    expect(salaryRowStatus(item({}), { state: "submitted", editable: false })).toBe("Awaiting approval");
    expect(salaryRowStatus(item({}), draft)).toBe("Saved in draft");
  });
});

describe("salary view summary", () => {
  const amounts = [
    { gross: 2_000_000, net: 1_800_000 },
    { gross: 1_500_000, net: 1_500_000 },
  ];
  it("totals every row when nothing is filtered", () => {
    expect(salaryViewSummary({ shown: 2, total: 2, editable: false, counted: amounts })).toBe(
      "2 employees · Gross ₹35,000 · Net Salary ₹33,000",
    );
  });

  it("labels filtered totals as the rows shown", () => {
    expect(
      salaryViewSummary({ shown: 1, total: 5, editable: false, counted: amounts.slice(0, 1) }),
    ).toBe("Showing 1 of 5 employees · Gross ₹20,000 · Net Salary ₹18,000 for the employees shown");
    expect(salaryViewSummary({ shown: 0, total: 1, editable: false, counted: [] })).toBe(
      "Showing 0 of 1 employee · Gross ₹0 · Net Salary ₹0 for the employees shown",
    );
  });

  it("totals only the selected rows while a draft is chosen", () => {
    expect(salaryViewSummary({ shown: 4, total: 4, editable: true, counted: amounts })).toBe(
      "4 employees · 2 selected · Gross ₹35,000 · Net Salary ₹33,000 for the selected employees",
    );
    expect(
      salaryViewSummary({ shown: 3, total: 4, editable: true, counted: amounts.slice(1) }),
    ).toBe(
      "Showing 3 of 4 employees · 1 selected · Gross ₹15,000 · Net Salary ₹15,000 for the selected employees shown",
    );
  });
});
