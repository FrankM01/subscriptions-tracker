import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "../../../shared/api";
import { expenseApi } from "../api";
import { categoryFixture, expenseFixture, pageFixture, summaryFixture } from "../fixtures";
import type { Expense, ExpenseCategory, ExpensePage, ExpenseMonthlySummary } from "../types";
import { useExpenseCategories, useExpenseMovements, useExpenseSummary } from "./queries";
import { useExpenseActions, type ActionResult } from "./actions";
function deferred<T>() {
  let resolve!: (value: T) => void; let reject!: (error: Error) => void;
  const promise = new Promise<T>((done, fail) => { resolve = done; reject = fail; });
  return { promise, resolve, reject };
}
afterEach(() => vi.restoreAllMocks());
it("retries category errors without inventing an empty successful catalog", async () => {
  vi.spyOn(expenseApi, "listExpenseCategories").mockRejectedValueOnce(new ApiError(500, "Catálogo no disponible")).mockResolvedValueOnce([categoryFixture()]);
  const { result } = renderHook(() => useExpenseCategories());
  await waitFor(() => expect(result.current.error).toBe("Catálogo no disponible"));
  act(() => result.current.reload());
  expect(result.current.loading).toBe(true);
  await waitFor(() => expect(result.current.categories).toEqual([categoryFixture()]));
  expect(result.current.error).toBe("");
});
it("ignores a superseded category reload", async () => {
  const old = deferred<ExpenseCategory[]>();
  vi.spyOn(expenseApi, "listExpenseCategories").mockReturnValueOnce(old.promise).mockResolvedValueOnce([categoryFixture()]);
  const { result } = renderHook(() => useExpenseCategories());
  act(() => result.current.reload());
  await waitFor(() => expect(result.current.categories).toHaveLength(1));
  await act(async () => old.resolve([]));
  expect(result.current.categories).toHaveLength(1);
});
it("does not query movements while analysis is selected and reloads on returning", async () => {
  const list = vi.spyOn(expenseApi, "listExpenses").mockResolvedValue(pageFixture());
  const { result, rerender } = renderHook(({ enabled }) => useExpenseMovements({ year: 2025, month: 11 }, enabled), { initialProps: { enabled: false } });
  expect(list).not.toHaveBeenCalled(); expect(result.current.loading).toBe(false);
  rerender({ enabled: true });
  await waitFor(() => expect(result.current.result?.items).toHaveLength(1));
  rerender({ enabled: false }); expect(result.current.result).toBeNull();
  rerender({ enabled: true });
  await waitFor(() => expect(list).toHaveBeenCalledTimes(2));
});
it("discards a page from an earlier filter and hides stale rows immediately", async () => {
  const old = deferred<ExpensePage>();
  vi.spyOn(expenseApi, "listExpenses").mockReturnValueOnce(old.promise).mockResolvedValueOnce(pageFixture("new"));
  const { result, rerender } = renderHook(({ search }) => useExpenseMovements({ year: 2025, month: 11, search }, true), { initialProps: { search: "old" } });
  rerender({ search: "new" });
  expect(result.current.result).toBeNull();
  await waitFor(() => expect(result.current.result?.items[0].expense_id).toBe("new"));
  await act(async () => old.resolve(pageFixture("old")));
  expect(result.current.result?.items[0].expense_id).toBe("new");
});
it("retries a failed page with the same pagination and filters", async () => {
  const list = vi.spyOn(expenseApi, "listExpenses").mockRejectedValueOnce(new ApiError(500, "Página no disponible")).mockResolvedValueOnce(pageFixture());
  const filters = { year: 2025, month: 11, offset: 50, limit: 50, state: "voided" as const };
  const { result } = renderHook(() => useExpenseMovements(filters, true));
  await waitFor(() => expect(result.current.error).toBe("Página no disponible"));
  act(() => result.current.reload());
  await waitFor(() => expect(result.current.result).not.toBeNull());
  expect(list).toHaveBeenLastCalledWith({ ...filters, category_id: undefined, subcategory_id: undefined, search: undefined });
});
it("never mixes summary results or errors from different periods", async () => {
  const old = deferred<ExpenseMonthlySummary>();
  vi.spyOn(expenseApi, "getExpenseMonthlySummary").mockReturnValueOnce(old.promise).mockResolvedValueOnce(summaryFixture(12));
  const { result, rerender } = renderHook(({ month }) => useExpenseSummary({ year: 2025, month }), { initialProps: { month: 11 } });
  rerender({ month: 12 });
  await waitFor(() => expect(result.current.summary?.month).toBe(12));
  await act(async () => old.reject(new ApiError(500, "Old failure")));
  expect(result.current.error).toBe(""); expect(result.current.summary?.month).toBe(12);
});
it("does not query again for equivalent filter objects", async () => {
  const summary = vi.spyOn(expenseApi, "getExpenseMonthlySummary").mockResolvedValue(summaryFixture());
  const { result, rerender } = renderHook(() => useExpenseSummary({ year: 2025, month: 11, search: "pan" }));
  await waitFor(() => expect(result.current.summary).not.toBeNull());
  rerender(); expect(summary).toHaveBeenCalledTimes(1);
});
it("suppresses repeated writes in the same tick and permits retry after conflict", async () => {
  const pending = deferred<Expense>();
  const save = vi.spyOn(expenseApi, "createExpense").mockReturnValueOnce(pending.promise).mockResolvedValueOnce(expenseFixture());
  const { result } = renderHook(() => useExpenseActions("new"));
  act(() => { void result.current.createExpense(expenseFixture()); void result.current.createExpense(expenseFixture()); });
  expect(save).toHaveBeenCalledTimes(1);
  await act(async () => pending.reject(new ApiError(409, "Clasificación archivada")));
  expect(result.current.error).toBe("Clasificación archivada"); expect(result.current.busy).toBe(false);
  await act(async () => { expect((await result.current.createExpense(expenseFixture())).ok).toBe(true); });
  expect(result.current.error).toBe("");
});
it("old writes cannot clear a new context's busy state or deliver callbacks", async () => {
  const old = deferred<Expense>(); const current = deferred<Expense>();
  vi.spyOn(expenseApi, "voidExpense").mockReturnValueOnce(old.promise).mockReturnValueOnce(current.promise);
  const { result, rerender } = renderHook(({ scope }) => useExpenseActions(scope), { initialProps: { scope: "old" } });
  let action!: Promise<ActionResult<Expense>>;
  act(() => { action = result.current.voidExpense("old"); });
  rerender({ scope: "new" }); act(() => { void result.current.voidExpense("new"); });
  await act(async () => old.resolve(expenseFixture()));
  await expect(action).resolves.toEqual({ ok: false, stale: true }); expect(result.current.busy).toBe(true);
  await act(async () => current.resolve(expenseFixture())); expect(result.current.busy).toBe(false);
});
it("ignores category write errors after unmount", async () => {
  const pending = deferred<Omit<ExpenseCategory, "subcategories">>();
  vi.spyOn(expenseApi, "updateExpenseCategory").mockReturnValue(pending.promise);
  const { result, unmount } = renderHook(() => useExpenseActions("categories"));
  let action!: ReturnType<typeof result.current.updateCategory>;
  act(() => { action = result.current.updateCategory("food", { is_active: false }); });
  unmount(); await act(async () => pending.reject(new ApiError(409, "Old conflict")));
  await expect(action).resolves.toEqual({ ok: false, stale: true });
});
it("uses the same guarded error/retry flow for subcategory mutations", async () => {
  const update = vi.spyOn(expenseApi, "updateExpenseSubcategory").mockRejectedValueOnce(new ApiError(409, "Nombre duplicado")).mockResolvedValueOnce(categoryFixture().subcategories[0]);
  const { result } = renderHook(() => useExpenseActions("child"));
  await act(async () => { await result.current.updateSubcategory("food", "drinks", { name: "Bebidas" }); });
  expect(result.current.error).toBe("Nombre duplicado");
  await act(async () => { await result.current.updateSubcategory("food", "drinks", { name: "Agua" }); });
  expect(result.current.error).toBe(""); expect(update).toHaveBeenCalledTimes(2);
});
