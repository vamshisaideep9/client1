"use client";

import * as React from "react";

import type { FilterOption } from "@/features/dashboard/filter-options";
import { staffOptions } from "@/features/dashboard/lead-list-url";
import { listAdminEmployees } from "@/lib/admin-api";

/**
 * Active Telecallers or Officers (Employees) of every department as people-filter
 * options ("Tara Caller · TC-LN7K9TARA"), keyed by staff code. Empty until
 * loaded or when the read fails; the filter then offers no choices.
 */
export function useAdminStaffOptions(role: "telecaller" | "employee"): FilterOption[] {
  const [options, setOptions] = React.useState<FilterOption[]>([]);
  React.useEffect(() => {
    let cancelled = false;
    void listAdminEmployees(undefined, role).then((res) => {
      if (cancelled || !res.ok) return;
      setOptions(
        staffOptions(
          res.data.map((member) => ({
            name: [member.first_name, member.last_name].filter(Boolean).join(" "),
            staff_code: member.staff_code,
          })),
        ),
      );
    });
    return () => {
      cancelled = true;
    };
  }, [role]);
  return options;
}
