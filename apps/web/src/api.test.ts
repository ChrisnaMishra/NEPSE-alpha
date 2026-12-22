import { describe, expect, it } from "vitest";
import { fmt, toCsv } from "./api";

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

describe("toCsv", () => {
  it("quotes and neutralises formulas but keeps numbers", () => {
    expect(toCsv([{ a: "=SUM(1)", b: -5, c: 'x,"y"' }])).toBe(`a,b,c\n'=SUM(1),-5,"x,""y"""\n`);
  });
});
