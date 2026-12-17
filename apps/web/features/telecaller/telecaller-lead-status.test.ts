import { describe, expect, it } from "vitest";

import {
  DISPOSITION_LABEL,
  DISPOSITION_OPTIONS,
  LEAD_CLOSED_MESSAGE,
  dispositionDotClass,
  leadStatusControls,
} from "./telecaller-lead-status";

// Round 6 S10b: a negative latest call refuses only Convert (the server's
// services/lead_lifecycle.py message); closing as not converted is allowed.
const NOT_INTERESTED =
  "The last decisive call was Not interested. Before converting, log a connected call or a callback request.";
const OPEN_WORK = "LN-00000042 is still in progress. Finish or close it first.";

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

  it("disables only Convert with the server's reason after a negative call", () => {
    const controls = leadStatusControls("working", {
      read_only: false,
      status_choices: [
        { status: "converted", allowed: false, reason: NOT_INTERESTED },
        { status: "closed", allowed: true, reason: null },
      ],
    });
    expect(controls.readOnly).toBe(false);
    expect(controls.options.map(({ value, current, allowed }) => ({ value, current, allowed }))).toEqual([
      { value: "working", current: true, allowed: false },
      { value: "converted", current: false, allowed: false },
      { value: "closed", current: false, allowed: true },
    ]);
    expect(controls.reasons).toEqual([NOT_INTERESTED]);
  });

  it("lists each refusal reason once", () => {
    const controls = leadStatusControls("assigned", {
      read_only: false,
      status_choices: [
        { status: "working", allowed: true, reason: null },
        { status: "converted", allowed: false, reason: NOT_INTERESTED },
        { status: "closed", allowed: false, reason: OPEN_WORK },
      ],
    });
    expect(controls.options.filter((option) => option.allowed).map((option) => option.value)).toEqual([
      "working",
    ]);
    expect(controls.reasons).toEqual([NOT_INTERESTED, OPEN_WORK]);
    const shared = leadStatusControls("working", {
      read_only: false,
      status_choices: [
        { status: "converted", allowed: false, reason: OPEN_WORK },
        { status: "closed", allowed: false, reason: OPEN_WORK },
      ],
    });
    expect(shared.reasons).toEqual([OPEN_WORK]);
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

describe("call outcomes (round 6 S10b)", () => {
  it("offers Not connected and Number does not exist in the call log", () => {
    expect(DISPOSITION_LABEL.not_connected).toBe("Not connected");
    expect(DISPOSITION_LABEL.number_not_exist).toBe("Number does not exist");
    expect(DISPOSITION_OPTIONS.map((option) => option.value)).toEqual([
      "connected",
      "no_answer",
      "busy",
      "switched_off",
      "not_connected",
      "wrong_number",
      "number_not_exist",
      "callback_requested",
      "not_interested",
    ]);
  });

  it("colours the negative outcomes like Not interested", () => {
    expect(dispositionDotClass("number_not_exist")).toBe("bg-destructive");
    expect(dispositionDotClass("wrong_number")).toBe("bg-destructive");
    expect(dispositionDotClass("not_connected")).toBe("bg-muted-foreground");
  });
});
