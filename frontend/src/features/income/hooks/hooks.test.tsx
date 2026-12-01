import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "../../../shared/api";
import { incomeApi } from "../api";
import type { Income, IncomePage } from "../types";
import { useIncomeMovements } from "./queries";
import { useIncomeActions, type ActionResult } from "./actions";

function deferred<T>() {
  let resolve!: (value: T) => void; let reject!: (error: unknown) => void;
  const promise = new Promise<T>((yes, no) => { resolve = yes; reject = no; });
  return { promise, resolve, reject };
}
const income: Income = { income_id: 'one', amount: '20.10', received_date: '2025-11-13', category_id: 'salary', account_id: 'bcp', source: null, notes: null, is_voided: false };
const page: IncomePage = { items: [income], total_count: 1, limit: 50, offset: 0 };
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it('discards obsolete movements and errors when month/account filters change', async () => {
  const old = deferred<IncomePage>();
  vi.spyOn(incomeApi, 'listIncomes').mockReturnValueOnce(old.promise).mockResolvedValueOnce(page);
  const { result, rerender } = renderHook(({ month, account_id }) => useIncomeMovements({ year: 2025, month, account_id }), { initialProps: { month: 10, account_id: 'cash' } });
  rerender({ month: 11, account_id: 'bcp' });
  await waitFor(() => expect(result.current.result).toEqual(page));
  await act(async () => old.reject(new ApiError(500, 'Old error')));
  expect(result.current.error).toBe(''); expect(result.current.result).toEqual(page);
});
it('does not reload equivalent filter objects', async () => {
  const list = vi.spyOn(incomeApi, 'listIncomes').mockResolvedValue(page);
  const { result, rerender } = renderHook(() => useIncomeMovements({ year: 2025, month: 11 }));
  await waitFor(() => expect(result.current.result).toEqual(page)); rerender(); expect(list).toHaveBeenCalledTimes(1);
});
it('prevents same-tick duplicate submissions and permits retry', async () => {
  const pending = deferred<Income>();
  const save = vi.spyOn(incomeApi, 'createIncome').mockReturnValueOnce(pending.promise).mockResolvedValueOnce(income);
  const { result } = renderHook(() => useIncomeActions('new'));
  act(() => { void result.current.createIncome(income); void result.current.createIncome(income); });
  expect(save).toHaveBeenCalledTimes(1);
  await act(async () => pending.reject(new ApiError(409, 'Category archived')));
  expect(result.current.error).toBe('Category archived'); expect(result.current.busy).toBe(false);
  await act(async () => { expect((await result.current.createIncome(income)).ok).toBe(true); });
});
it('does not deliver a write or clear busy state after navigation to another scope', async () => {
  const old = deferred<Income>(); const current = deferred<Income>();
  vi.spyOn(incomeApi, 'voidIncome').mockReturnValueOnce(old.promise).mockReturnValueOnce(current.promise);
  const { result, rerender } = renderHook(({ scope }) => useIncomeActions(scope), { initialProps: { scope: 'old' } });
  let action!: Promise<ActionResult<Income>>;
  act(() => { action = result.current.voidIncome('old'); });
  rerender({ scope: 'new' }); act(() => { void result.current.voidIncome('new'); });
  await act(async () => old.resolve(income));
  expect(await action).toEqual({ ok: false, stale: true }); expect(result.current.busy).toBe(true);
  await act(async () => current.resolve(income)); expect(result.current.busy).toBe(false);
});
