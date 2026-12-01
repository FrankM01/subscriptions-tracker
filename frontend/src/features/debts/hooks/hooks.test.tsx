import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "../../../shared/api";
import { debtApi } from "../api";
import { debtFixture } from "../fixtures";
import type { DebtInstallment, DebtMonthlySummary } from "../types";
import { useDebts, useDebtDetail, useDebtMonthlySummary } from "./queries";
import { useDebtActions } from "./actions";

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (error: Error) => void;
  const promise = new Promise<T>((done, fail) => { resolve = done; reject = fail; });
  return { promise, resolve, reject };
}
const summary = (month: number): DebtMonthlySummary => ({
  year: 2025, month, pending_count: month, paid_count: 0, total_pending: `${month}.00`, total_paid: "0.00",
  overdue_before_month_count: 0, total_overdue_before_month: "0.00",
});
afterEach(() => vi.restoreAllMocks());

it("retries the catalog and ignores the superseded response", async () => {
  const old = deferred<ReturnType<typeof debtFixture>[]>();
  const newer = debtFixture("new", { name: "Actual" });
  vi.spyOn(debtApi, "listDebts").mockReturnValueOnce(old.promise).mockResolvedValueOnce([newer]);
  const { result } = renderHook(() => useDebts());
  expect(result.current.loading).toBe(true);
  act(() => result.current.reload());
  await waitFor(() => expect(result.current.debts).toEqual([newer]));
  await act(async () => old.resolve([debtFixture("old")]));
  expect(result.current.debts).toEqual([newer]);
});

it("offers catalog retry without retaining an error or inventing results", async () => {
  const list = vi.spyOn(debtApi, "listDebts").mockRejectedValueOnce(new ApiError(500, "Sin conexión"))
    .mockResolvedValueOnce([debtFixture()]);
  const { result } = renderHook(() => useDebts());
  await waitFor(() => expect(result.current.error).toBe("Sin conexión"));
  expect(result.current.debts).toEqual([]);
  act(() => result.current.reload());
  await waitFor(() => expect(result.current.debts).toHaveLength(1));
  expect(result.current.error).toBe(""); expect(list).toHaveBeenCalledTimes(2);
});

it("never replaces the new debt with a response from a previous route", async () => {
  const old = deferred<ReturnType<typeof debtFixture>>();
  const current = deferred<ReturnType<typeof debtFixture>>();
  vi.spyOn(debtApi, "getDebt").mockReturnValueOnce(old.promise).mockReturnValueOnce(current.promise);
  const { result, rerender } = renderHook(({ id }) => useDebtDetail(id), { initialProps: { id: "old" } });
  rerender({ id: "current" });
  expect(result.current.loading).toBe(true); expect(result.current.debt).toBeNull();
  await act(async () => current.resolve(debtFixture("current")));
  await act(async () => old.resolve(debtFixture("old")));
  expect(result.current.debt?.debt_id).toBe("current");
});

it.each([404, 422])("keeps the missing-debt message for status %s", async (status) => {
  vi.spyOn(debtApi, "getDebt").mockRejectedValue(new ApiError(status, "Driver detail"));
  const { result } = renderHook(() => useDebtDetail("missing"));
  await waitFor(() => expect(result.current.error).toBe("No encontramos esta deuda."));
  expect(result.current.debt).toBeNull();
});

it("keeps period totals hidden until the selected period loads and ignores earlier failures", async () => {
  const old = deferred<DebtMonthlySummary>();
  const current = deferred<DebtMonthlySummary>();
  const api = vi.spyOn(debtApi, "getDebtMonthlySummary").mockReturnValueOnce(old.promise).mockReturnValueOnce(current.promise);
  const { result, rerender } = renderHook(({ month }) => useDebtMonthlySummary(2025, month), { initialProps: { month: 1 } });
  rerender({ month: 2 });
  expect(result.current.summary).toBeNull(); expect(result.current.loading).toBe(true);
  await act(async () => current.resolve(summary(2)));
  await act(async () => old.reject(new ApiError(500, "Old failure")));
  expect(result.current.summary).toEqual(summary(2)); expect(result.current.error).toBe("");
  expect(api).toHaveBeenLastCalledWith(2025, 2);
});

it("retries the summary without exposing stale totals while loading", async () => {
  const next = deferred<DebtMonthlySummary>();
  vi.spyOn(debtApi, "getDebtMonthlySummary").mockResolvedValueOnce(summary(1)).mockReturnValueOnce(next.promise);
  const { result } = renderHook(() => useDebtMonthlySummary(2025, 1));
  await waitFor(() => expect(result.current.summary).toEqual(summary(1)));
  act(() => result.current.reload());
  expect(result.current.summary).toBeNull(); expect(result.current.loading).toBe(true);
  await act(async () => next.resolve(summary(1)));
  expect(result.current.summary).toEqual(summary(1));
});

it("prevents two same-tick payment submissions and resets busy after completion", async () => {
  const payment = deferred<DebtInstallment>();
  const confirm = vi.spyOn(debtApi, "confirmDebtPayment").mockReturnValue(payment.promise);
  const { result } = renderHook(() => useDebtActions("loan"));
  let first!: Promise<DebtInstallment | null>;
  let second!: Promise<DebtInstallment | null>;
  act(() => {
    first = result.current.confirmDebtPayment("loan", "quota2", "2025-01-01");
    second = result.current.confirmDebtPayment("loan", "quota2", "2025-01-01");
  });
  expect(result.current.busy).toBe(true); expect(confirm).toHaveBeenCalledTimes(1);
  await expect(second).resolves.toBeNull();
  const paid = { ...debtFixture().installments[0], paid_date: "2025-01-01", status: "paid" as const };
  await act(async () => payment.resolve(paid));
  await expect(first).resolves.toEqual(paid);
  expect(result.current.busy).toBe(false);
});

it("keeps action conflicts available for a retry and clears them on success", async () => {
  const row = debtFixture().installments[0];
  vi.spyOn(debtApi, "undoDebtPayment").mockRejectedValueOnce(new ApiError(409, "Conflicto de cuota")).mockResolvedValueOnce(row);
  const { result } = renderHook(() => useDebtActions("loan"));
  await act(async () => { expect(await result.current.undoDebtPayment("loan", "quota2")).toBeNull(); });
  expect(result.current.error).toBe("Conflicto de cuota"); expect(result.current.busy).toBe(false);
  await act(async () => { await result.current.undoDebtPayment("loan", "quota2"); });
  expect(result.current.error).toBe("");
});

it("preserves the operation-specific fallback for archive failures", async () => {
  vi.spyOn(debtApi, "updateDebt").mockRejectedValue(new TypeError("unexpected"));
  const { result } = renderHook(() => useDebtActions("loan"));
  await act(async () => { await result.current.updateDebt("loan", { is_active: false }, "No se pudo actualizar la deuda."); });
  expect(result.current.error).toBe("No se pudo actualizar la deuda.");
});

it("does not deliver an old action result or clear a newer action's busy state", async () => {
  const old = deferred<DebtInstallment>(); const newer = deferred<DebtInstallment>();
  vi.spyOn(debtApi, "confirmDebtPayment").mockReturnValueOnce(old.promise).mockReturnValueOnce(newer.promise);
  const { result, rerender } = renderHook(({ id }) => useDebtActions(id), { initialProps: { id: "old" } });
  let oldResult!: Promise<DebtInstallment | null>;
  act(() => { oldResult = result.current.confirmDebtPayment("old", "quota2", "2025-01-01"); });
  rerender({ id: "new" });
  let newResult!: Promise<DebtInstallment | null>;
  act(() => { newResult = result.current.confirmDebtPayment("new", "quota2", "2025-01-01"); });
  await act(async () => old.resolve(debtFixture("old").installments[0]));
  await expect(oldResult).resolves.toBeNull(); expect(result.current.busy).toBe(true);
  await act(async () => newer.resolve(debtFixture("new").installments[0]));
  await expect(newResult).resolves.toMatchObject({ debt_id: "new" }); expect(result.current.busy).toBe(false);
});

it("does not surface action failures after switching debts", async () => {
  const old = deferred<DebtInstallment>();
  vi.spyOn(debtApi, "undoDebtPayment").mockReturnValueOnce(old.promise);
  const { result, rerender } = renderHook(({ id }) => useDebtActions(id), { initialProps: { id: "old" } });
  act(() => { void result.current.undoDebtPayment("old", "quota2"); });
  rerender({ id: "new" });
  await act(async () => old.reject(new ApiError(409, "Old conflict")));
  expect(result.current.error).toBe(""); expect(result.current.busy).toBe(false);
});

it("discards mutation callbacks after unmounting", async () => {
  const old = deferred<DebtInstallment>();
  vi.spyOn(debtApi, "undoDebtPayment").mockReturnValue(old.promise);
  const { result, unmount } = renderHook(() => useDebtActions("loan"));
  let pending!: Promise<DebtInstallment | null>;
  act(() => { pending = result.current.undoDebtPayment("loan", "quota2"); });
  unmount();
  await act(async () => old.resolve(debtFixture().installments[0]));
  await expect(pending).resolves.toBeNull();
});
