import { expect, it } from "vitest";
import { formatPeriod, parsePeriod } from "./periods";
import { parseAmount } from "./amounts";

it.each([null, "", "2026-1", "1899-12", "2026-00", "2026-13", "10000-01", "invalid"])(
  "rejects invalid monthly periods (%s)", (value) => { expect(parsePeriod(value)).toBeNull(); },
);

it("keeps valid limits, localized period labels and invalid label fallback", () => {
  expect(parsePeriod("1900-01")).toEqual({ year: 1900, month: 1 });
  expect(parsePeriod("9999-12")).toEqual({ year: 9999, month: 12 });
  expect(formatPeriod("2026-11")).toBe("noviembre de 2026");
  expect(formatPeriod("invalid")).toBe("invalid");
});

it.each([
  [" 8,10 ", "8.10"], ["0.01", "0.01"], ["9999999.99", "9999999.99"],
  ["0", null], ["-1", null], ["1.001", null], ["10000000", null], ["NaN", null],
])("preserves shared personal amount parsing (%s)", (value, expected) => {
  expect(parseAmount(value)).toBe(expected);
});
