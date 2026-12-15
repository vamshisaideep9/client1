/** HTML datetime-local values here always represent India Standard Time. */
export function timeInputIST(value?: string | null): string {
  if (!value) return "";
  return new Date(Date.parse(value) + 330 * 60_000).toISOString().slice(0, 19);
}

export function instantFromIST(value: string): string | null {
  return value ? new Date(value + "+05:30").toISOString() : null;
}
