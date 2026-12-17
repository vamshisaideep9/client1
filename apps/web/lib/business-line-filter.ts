// The API's department filters accept only "loans" or "real_estate"
// (`business_line: Literal["loans", "real_estate"]`). A filter bar's "all"
// sentinel, an empty value and the old "Both departments" option ("both")
// all mean "no filter", so they must be left out of the request rather than
// sent and rejected with a 422.

export type FilterableBusinessLine = "loans" | "real_estate";

/** The department to send to the API, or undefined for "every department". */
export function businessLineFilter(value: string | null | undefined): FilterableBusinessLine | undefined {
  return value === "loans" || value === "real_estate" ? value : undefined;
}
