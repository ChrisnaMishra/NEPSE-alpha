import { describe, expect, it } from "vitest";
import { alertsToShow, inQuietHours } from "./notify";

describe("notifications", () => {
  it("handles quiet hours, also across midnight", () => {
    expect([21, 22, 3, 5, 6].map((h) => inQuietHours(h, 22, 6))).toEqual([false, true, true, true, false]);
    expect([8, 9, 16, 17].map((h) => inQuietHours(h, 9, 17))).toEqual([false, true, true, false]);
    expect(inQuietHours(3, null, null) || inQuietHours(3, 5, 5)).toBe(false);
  });
  it("shows only new, unread alerts of the chosen types", () => {
    const e = (id: number, kind: string, read = false) => ({ id, kind, read, message: "" });
    const events = [e(4, "signal_buy"), e(3, "price_above"), e(2, "signal_buy", true), e(1, "signal_buy")];
    expect(alertsToShow(events, 1, null).map((x) => x.id)).toEqual([3, 4]);
    expect(alertsToShow(events, 0, ["signal_buy"]).map((x) => x.id)).toEqual([1, 4]);
  });
});
