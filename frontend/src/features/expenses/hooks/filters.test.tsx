import { act, renderHook } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import type { ReactNode } from "react";
import * as format from "../../../shared/lib/format";
import { useExpenseFilters } from "./filters";
afterEach(() => vi.restoreAllMocks());
function open(path: string) {
  return renderHook(() => useExpenseFilters(), { wrapper: ({ children }: { children: ReactNode }) => <MemoryRouter initialEntries={[path]}>{children}</MemoryRouter> });
}
it.each(["0", "-1", "1.5", "abc", "1000001"])("normalizes invalid page %s", (page) => {
  const { result } = open(`/gastos?page=${page}`);
  expect(result.current.page).toBe(1); expect(result.current.listFilters.offset).toBe(0);
});
it("defaults to Lima period, active rows and movements for invalid URL values", () => {
  vi.spyOn(format, "todayInLima").mockReturnValue("2026-11-30");
  const { result } = open("/gastos?period=2025-13&view=unknown&state=unknown");
  expect(result.current.period).toBe("2026-11"); expect(result.current.analysis).toBe(false); expect(result.current.state).toBe("active");
});
it("shares period and classification across views but does not send state/page to summary", () => {
  const { result } = open("/gastos?period=2025-11&category_id=food&subcategory_id=drinks&search=pan&state=voided&page=3");
  expect(result.current.listFilters).toEqual({ year: 2025, month: 11, category_id: "food", subcategory_id: "drinks", search: "pan", state: "voided", limit: 50, offset: 100 });
  act(() => result.current.changeFilters({ view: "analysis" }));
  expect(result.current.page).toBe(1); expect(result.current.analysis).toBe(true);
  expect(result.current.summaryFilters).toEqual({ year: 2025, month: 11, category_id: "food", subcategory_id: "drinks", search: "pan" });
  expect(result.current.state).toBe("voided");
});
it("clears the child and page on category change while retaining other filters", () => {
  const { result } = open("/gastos?period=2025-11&category_id=food&subcategory_id=drinks&search=pan&page=4");
  act(() => result.current.changeFilters({ category_id: "health" }));
  expect(result.current.subcategoryId).toBe(""); expect(result.current.page).toBe(1); expect(result.current.search).toBe("pan");
});
it("clears filters while retaining analysis and month", () => {
  const { result } = open("/gastos?period=2025-11&view=analysis&category_id=food&search=pan&state=all&page=4");
  act(() => result.current.clearFilters());
  expect(result.current.scope).toBe("period=2025-11&view=analysis"); expect(result.current.state).toBe("active");
});
it("paginates without discarding filters and replaces invalidated last pages", () => {
  const { result } = open("/gastos?period=2025-11&search=pan&page=3");
  act(() => result.current.setPage(2, true));
  expect(result.current.page).toBe(2); expect(result.current.listFilters.offset).toBe(50); expect(result.current.search).toBe("pan");
});
