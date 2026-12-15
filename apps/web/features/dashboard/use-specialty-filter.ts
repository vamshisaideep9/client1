"use client";

import * as React from "react";

import { useAuth } from "@/components/auth/session-provider";

import { defaultProductIds } from "./product-specialty";
import { useMe } from "./me-provider";
import { roleProfileFor } from "./role-badge";

/** The signed-in Telecaller's or Officer's own product specialty id, if any. */
export function useOwnSpecialtyId(): string | null {
  const { session } = useAuth();
  const { me } = useMe();
  if (!session || (session.role !== "telecaller" && session.role !== "employee")) return null;
  return roleProfileFor(me?.roleProfiles, session.role, session.businessLine)?.loan_specialty_id ?? null;
}

/**
 * The product filter's default for a list: the caller's specialty ("My
 * product"), or every product when `enabled` is false (off the loans line, or
 * a link that asks for the whole list). The list keeps its product choice in
 * the URL, so a home link's `?product=` and a cleared chip (`product=all`)
 * win over this default and survive opening a lead and coming back.
 */
export function useDefaultProductIds(enabled: boolean): { specialtyId: string | null; productIds: string[] } {
  const specialtyId = useOwnSpecialtyId();
  const preset = enabled ? specialtyId : null;
  const productIds = React.useMemo(() => defaultProductIds(preset), [preset]);
  return { specialtyId, productIds };
}
