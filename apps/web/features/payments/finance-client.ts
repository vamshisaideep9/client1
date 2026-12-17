import type { components } from "@contracts/generated/schema";
import { apiRequest, type ApiResponse } from "@/lib/api/client";

export type FinanceSchema = components["schemas"];
export type Run = FinanceSchema["RunSummary"];
export type Detail = FinanceSchema["RunDetail"];
export type Candidate = FinanceSchema["Candidate"];
export type Line = Run["business_line"];
export type Category = Run["category"];
export const categories: Record<Category, string> = {
  salary: "Monthly payroll",
  commission: "Agent commissions",
  cashback: "Fee cashback",
  referral_bonus: "Referral bonuses",
  contest_reward: "Agent contest prizes",
};
export async function finance<T>(path: string, options?: Parameters<typeof apiRequest>[1]) {
  const result: ApiResponse<T> = await apiRequest<T>("/api/v1/finance" + path, options);
  if (!result.ok) throw new Error(result.error);
  return result.data;
}
export const selectClass =
  "rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground aria-invalid:border-destructive";
export function message(error: unknown) {
  return error instanceof Error ? error.message : "Could not load finance data.";
}
