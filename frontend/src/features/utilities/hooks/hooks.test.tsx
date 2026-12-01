import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "../../../shared/api";
import * as format from "../../../shared/lib/format";
import { utilityApi } from "../api";
import type { Utility, UtilityEntry, UtilityMonthlySummary } from "../types";
import { useUtilityCatalog, useUtilityDetail, useUtilitySummary, useUtilityPeriod } from "./queries";
import { useUtilityActions, type ActionResult } from "./actions";
const utility = (id = "light"): Utility => ({ utility_id: id, name: id, provider: null, is_active: true });
const entry = (id = "light"): UtilityEntry => ({ entry_id: id, utility_id: id, year: 2025, month: 11, amount: "10.00", due_date: null, paid_date: null, notes: null, status: "pending" });
const summary = (month = 11): UtilityMonthlySummary => ({ year: 2025, month, pending_count: 1, paid_count: 0, total_pending: "10.00", total_paid: "0.00" });
function deferred<T>() {
  let resolve!: (value: T) => void; let reject!: (error: Error) => void;
  const promise = new Promise<T>((done, fail) => { resolve = done; reject = fail; });
  return { promise, resolve, reject };
}
afterEach(() => vi.restoreAllMocks());
it("publishes the catalog, totals and all histories together", async () => {
  const history = deferred<UtilityEntry[]>();
  vi.spyOn(utilityApi, "listUtilities").mockResolvedValue([utility()]);
  vi.spyOn(utilityApi, "getUtilityMonthlySummary").mockResolvedValue(summary());
  vi.spyOn(utilityApi, "listUtilityEntries").mockReturnValue(history.promise);
  const { result } = renderHook(() => useUtilityCatalog("2025-11"));
  await waitFor(() => expect(utilityApi.listUtilityEntries).toHaveBeenCalledWith("light"));
  expect(result.current.utilities).toEqual([]); expect(result.current.summary).toBeNull();
  await act(async () => history.resolve([entry()]));
  expect(result.current.histories.light).toEqual([entry()]); expect(result.current.utilities).toEqual([utility()]);
});
it("retries the whole catalog group after a history failure", async () => {
  const catalog = vi.spyOn(utilityApi, "listUtilities").mockResolvedValue([utility()]);
  const totals = vi.spyOn(utilityApi, "getUtilityMonthlySummary").mockResolvedValue(summary());
  vi.spyOn(utilityApi, "listUtilityEntries").mockRejectedValueOnce(new ApiError(500, "Historial no disponible")).mockResolvedValueOnce([]);
  const { result } = renderHook(() => useUtilityCatalog("2025-11"));
  await waitFor(() => expect(result.current.error).toBe("Historial no disponible"));
  expect(result.current.summary).toBeNull();
  act(() => result.current.reload());
  await waitFor(() => expect(result.current.utilities).toHaveLength(1));
  expect(catalog).toHaveBeenCalledTimes(2); expect(totals).toHaveBeenCalledTimes(2);
});
it("discards catalog responses from a previous month", async () => {
  const old = deferred<UtilityMonthlySummary>();
  vi.spyOn(utilityApi, "listUtilities").mockResolvedValue([utility()]);
  vi.spyOn(utilityApi, "listUtilityEntries").mockResolvedValue([]);
  vi.spyOn(utilityApi, "getUtilityMonthlySummary").mockReturnValueOnce(old.promise).mockResolvedValueOnce(summary(12));
  const { result, rerender } = renderHook(({ period }) => useUtilityCatalog(period), { initialProps: { period: "2025-11" } });
  rerender({ period: "2025-12" });
  await waitFor(() => expect(result.current.summary?.month).toBe(12));
  await act(async () => old.resolve(summary()));
  expect(result.current.summary?.month).toBe(12);
});
it("joins detail with history and ignores previous service results", async () => {
  const old = deferred<UtilityEntry[]>();
  vi.spyOn(utilityApi, "getUtility").mockImplementation(async (id) => utility(id));
  vi.spyOn(utilityApi, "listUtilityEntries").mockReturnValueOnce(old.promise).mockResolvedValueOnce([entry("water")]);
  const { result, rerender } = renderHook(({ id }) => useUtilityDetail(id), { initialProps: { id: "light" } });
  expect(result.current.utility).toBeNull();
  rerender({ id: "water" });
  await waitFor(() => expect(result.current.utility?.utility_id).toBe("water"));
  await act(async () => old.resolve([entry()]));
  expect(result.current.history).toEqual([entry("water")]);
});
it.each([404, 422])("maps missing detail status %s and supports retry", async (status) => {
  vi.spyOn(utilityApi, "getUtility").mockRejectedValueOnce(new ApiError(status, "Internal message")).mockResolvedValueOnce(utility());
  vi.spyOn(utilityApi, "listUtilityEntries").mockResolvedValue([]);
  const { result } = renderHook(() => useUtilityDetail("light"));
  await waitFor(() => expect(result.current.error).toBe("No encontramos este servicio."));
  act(() => result.current.reload());
  await waitFor(() => expect(result.current.utility).toEqual(utility()));
});
it("does not allow superseded summary results or errors to replace the selected month", async () => {
  const old = deferred<UtilityMonthlySummary>();
  vi.spyOn(utilityApi, "getUtilityMonthlySummary").mockReturnValueOnce(old.promise).mockResolvedValueOnce(summary(12));
  const { result, rerender } = renderHook(({ period }) => useUtilitySummary(period), { initialProps: { period: "2025-11" } });
  rerender({ period: "2025-12" });
  await waitFor(() => expect(result.current.summary?.month).toBe(12));
  await act(async () => old.reject(new ApiError(500, "Old failure")));
  expect(result.current.error).toBe(""); expect(result.current.summary?.month).toBe(12);
});
it.each([null, "invalid", "1899-12", "2025-13"])("uses Lima month for invalid period %s", (value) => {
  vi.spyOn(format, "todayInLima").mockReturnValue("2026-11-30");
  const { result } = renderHook(() => useUtilityPeriod(value));
  expect(result.current).toBe("2026-11");
});
it("preserves valid historical periods", () => {
  const { result } = renderHook(() => useUtilityPeriod("1900-01")); expect(result.current).toBe("1900-01");
});
it("prevents same-tick duplicate writes and allows retry after conflict", async () => {
  const pending = deferred<UtilityEntry>();
  const confirm = vi.spyOn(utilityApi, "confirmUtilityPayment").mockReturnValueOnce(pending.promise).mockResolvedValueOnce(entry());
  const { result } = renderHook(() => useUtilityActions("light"));
  act(() => { void result.current.confirmPayment("light", "entry", {}); void result.current.confirmPayment("light", "entry", {}); });
  expect(confirm).toHaveBeenCalledTimes(1);
  await act(async () => pending.reject(new ApiError(409, "Ya pagado")));
  expect(result.current.error).toBe("Ya pagado"); expect(result.current.busy).toBe(false);
  await act(async () => { expect((await result.current.confirmPayment("light", "entry", {})).ok).toBe(true); });
  expect(result.current.error).toBe("");
});
it("invalidates old actions without clearing a new operation's busy state", async () => {
  const old = deferred<UtilityEntry>(); const current = deferred<UtilityEntry>();
  vi.spyOn(utilityApi, "undoUtilityPayment").mockReturnValueOnce(old.promise).mockReturnValueOnce(current.promise);
  const { result, rerender } = renderHook(({ scope }) => useUtilityActions(scope), { initialProps: { scope: "old" } });
  let action!: Promise<ActionResult<UtilityEntry>>;
  act(() => { action = result.current.undoPayment("old", "entry"); });
  rerender({ scope: "new" });
  act(() => { void result.current.undoPayment("new", "entry"); });
  await act(async () => old.reject(new ApiError(409, "Old conflict")));
  await expect(action).resolves.toEqual({ ok: false, stale: true });
  expect(result.current.busy).toBe(true); expect(result.current.error).toBe("");
  await act(async () => current.resolve(entry("new"))); expect(result.current.busy).toBe(false);
});
it("suppresses success callbacks after unmount", async () => {
  const pending = deferred<Utility>();
  vi.spyOn(utilityApi, "createUtility").mockReturnValue(pending.promise);
  const { result, unmount } = renderHook(() => useUtilityActions("create"));
  let action!: Promise<ActionResult<Utility>>;
  act(() => { action = result.current.createUtility({ name: "Luz" }); });
  unmount(); await act(async () => pending.resolve(utility()));
  await expect(action).resolves.toEqual({ ok: false, stale: true });
});
