import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { RecordRefBadge, RecordRefList, RecordRefText } from "./record-ref";

describe("record reference display", () => {
  it("shows the API-formatted reference as tabular monospace text", () => {
    const markup = renderToStaticMarkup(<RecordRefText value="LN-00000123" />);
    expect(markup).toContain("LN-00000123");
    expect(markup).toContain("font-mono");
  });

  it("renders nothing without a reference", () => {
    expect(renderToStaticMarkup(<RecordRefText value={undefined} />)).toBe("");
    expect(renderToStaticMarkup(<RecordRefList values={null} />)).toBe("");
    expect(renderToStaticMarkup(<RecordRefBadge value={null} />)).toBe("");
  });

  it("lists several references", () => {
    expect(renderToStaticMarkup(<RecordRefList values={["LN-00000004", "RE-00000002"]} />)).toContain(
      "LN-00000004, RE-00000002",
    );
  });

  it.each([
    ["LN-00000123", "Loan ref"],
    ["RE-00000123", "Deal ref"],
    ["CC-00000123", "Card ref"],
    ["IN-00000123", "Insurance ref"],
  ])("labels %s as %s with a full-size copy button", (value, label) => {
    const markup = renderToStaticMarkup(<RecordRefBadge value={value} />);
    expect(markup).toContain(label);
    expect(markup).toContain(`aria-label="Copy reference ${value}"`);
    expect(markup).toContain("h-11 w-11");
    expect(markup).toContain('aria-live="polite"');
  });

  it("accepts an explicit label and spoken name", () => {
    const markup = renderToStaticMarkup(
      <RecordRefBadge value="LN-00000001" label="Application ref" name="application reference" />,
    );
    expect(markup).toContain("Application ref");
    expect(markup).toContain('aria-label="Copy application reference LN-00000001"');
  });
});
