import { describe, expect, it } from "vitest";
import { fmt } from "./api";

describe("fmt", () => {
  it("formats percentages with sign", () => {
    expect(fmt.pct(0.1234)).toBe("+12.34%");
    expect(fmt.pct(-0.05, 1)).toBe("-5.0%");
    expect(fmt.pct(null)).toBe("—");
  });
  it("never invents a number for missing values", () => {
    expect(fmt.num(undefined)).toBe("—");
  });
});
