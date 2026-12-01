import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../../shared/api";
import { expenseApi } from "../api";
import type { ExpenseInput, ExpenseCategoryUpdateInput } from "../types";
export type ActionResult<T> = { ok: true; data: T } | { ok: false; stale: boolean };
export function useExpenseActions(scope: string) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  const generation = useRef(0);
  useEffect(() => {
    const version = ++generation.current;
    pending.current = false; setBusy(false); setError("");
    return () => { if (generation.current === version) generation.current++; };
  }, [scope]);
  async function run<T>(operation: () => Promise<T>, fallback = "No se pudo guardar. Intenta nuevamente."): Promise<ActionResult<T>> {
    if (pending.current) return { ok: false, stale: true };
    const version = generation.current;
    pending.current = true; setBusy(true); setError("");
    try {
      const data = await operation();
      return generation.current === version ? { ok: true, data } : { ok: false, stale: true };
    } catch (caught: unknown) {
      const stale = generation.current !== version;
      if (!stale) setError(caught instanceof ApiError ? caught.message : fallback);
      return { ok: false, stale };
    } finally {
      if (generation.current === version) { pending.current = false; setBusy(false); }
    }
  }
  return { busy, error, setError,
    createExpense: (input: ExpenseInput) => run(() => expenseApi.createExpense(input)),
    updateExpense: (id: string, input: Partial<ExpenseInput>) => run(() => expenseApi.updateExpense(id, input)),
    voidExpense: (id: string) => run(() => expenseApi.voidExpense(id)),
    restoreExpense: (id: string) => run(() => expenseApi.restoreExpense(id)),
    createCategory: (name: string) => run(() => expenseApi.createExpenseCategory(name)),
    updateCategory: (id: string, input: ExpenseCategoryUpdateInput) => run(() => expenseApi.updateExpenseCategory(id, input)),
    createSubcategory: (parentId: string, name: string) => run(() => expenseApi.createExpenseSubcategory(parentId, name)),
    updateSubcategory: (parentId: string, id: string, input: ExpenseCategoryUpdateInput) => run(() => expenseApi.updateExpenseSubcategory(parentId, id, input)),
  };
}
