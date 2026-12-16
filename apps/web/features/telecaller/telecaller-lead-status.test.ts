import { describe, expect, it } from "vitest";

import { LEAD_CLOSED_MESSAGE, leadStatusControls } from "./telecaller-lead-status";

const NOT_INTERESTED =
  "The last call was Not interested — keep following up; this lead can't be closed or converted.";

describe("leadStatusControls (round 5 lead lifecycle)", () => {
  it("makes a closed lead read-only, with no status buttons", () => {
    expect(leadStatusControls("closed", { read_only: true, status_choices: [] })).toEqual({
      readOnly: true,
      options: [],
      reasons: [],
    });
    // An older API without lifecycle still treats closed as final.
    expect(leadStatusControls("closed").readOnly).toBe(true);
    expect(LEAD_CLOSED_MESSAGE).toBe("This lead is closed. It can't be changed or reopened.");
  });

  it("disables Close and Convert with the server's reason after a Not interested call", () => {
    const controls = leadStatusControls("working", {
      read_only: false,
      status_choices: [
        { status: "converted", allowed: false, reason: NOT_INTERESTED },
        { status: "closed", allowed: false, reason: NOT_INTERESTED },
      ],
    });
    expect(controls.readOnly).toBe(false);
    expect(controls.options.map(({ value, current, allowed }) => ({ value, current, allowed }))).toEqual([
      { value: "working", current: true, allowed: false },
      { value: "converted", current: false, allowed: false },
      { value: "closed", current: false, allowed: false },
    ]);
    // One reason, shown once even though two buttons share it.
    expect(controls.reasons).toEqual([NOT_INTERESTED]);
  });

  it("keeps Working available on an assigned lead after a Not interested call", () => {
    const controls = leadStatusControls("assigned", {
      read_only: false,
      status_choices: [
        { status: "working", allowed: true, reason: null },
        { status: "converted", allowed: false, reason: NOT_INTERESTED },
        { status: "closed", allowed: false, reason: NOT_INTERESTED },
      ],
    });
    expect(controls.options.filter((option) => option.allowed).map((option) => option.value)).toEqual([
      "working",
    ]);
  });

  it("offers only Close on a converted lead", () => {
    const fromServer = leadStatusControls("converted", {
      read_only: false,
      status_choices: [{ status: "closed", allowed: true, reason: null }],
    });
    expect(fromServer.options.map(({ value, current, allowed }) => ({ value, current, allowed }))).toEqual([
      { value: "converted", current: true, allowed: false },
      { value: "closed", current: false, allowed: true },
    ]);
    expect(fromServer.reasons).toEqual([]);
    // Same shape when no lifecycle was sent.
    expect(leadStatusControls("converted").options.map((option) => option.value)).toEqual([
      "converted",
      "closed",
    ]);
  });

  it("names the open application that blocks closing", () => {
    const blocked = "LN-00000012 is still in progress. Finish or close it first.";
    const controls = leadStatusControls("converted", {
      read_only: false,
      status_choices: [{ status: "closed", allowed: false, reason: blocked }],
    });
    expect(controls.options.find((option) => option.value === "closed")).toMatchObject({
      allowed: false,
      reason: blocked,
    });
    expect(controls.reasons).toEqual([blocked]);
  });
});
