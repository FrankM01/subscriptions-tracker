import { useCallback, useEffect, useState } from "react";
import { ApiError } from "../../../shared/api";
import { expenseApi } from "../api";
import type { ExpenseFilters, ExpenseSummaryFilters } from "../types";
const message = (error: unknown, fallback: string) => error instanceof ApiError ? error.message : fallback;
const catalogFailure = (error: unknown) => message(error, "No se pudieron cargar las categorías.");
const listFailure = (error: unknown) => message(error, "No se pudieron cargar los gastos.");
const summaryFailure = (error: unknown) => message(error, "No se pudo cargar el resumen de gastos.");
function useExpenseQuery<T>(key: string, load: () => Promise<T>, failure: (error: unknown) => string, enabled = true) {
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{ key: string; revision: number; data: T | null; loading: boolean; error: string }>({
    key, revision, data: null, loading: true, error: "",
  });
  useEffect(() => {
    if (!enabled) return;
    let active = true;
    setState({ key, revision, data: null, loading: true, error: "" });
    load().then((data) => {
      if (active) setState({ key, revision, data, loading: false, error: "" });
    }).catch((error: unknown) => {
      if (active) setState({ key, revision, data: null, loading: false, error: failure(error) });
    });
    return () => { active = false; };
  }, [key, revision, load, failure, enabled]);
  const reload = useCallback(() => setRevision((value) => value + 1), []);
  const current = enabled && state.key === key && state.revision === revision;
  return { data: current ? state.data : null, loading: enabled && (!current || state.loading), error: current ? state.error : "", reload };
}

export function useExpenseCategories() {
  const load = useCallback(() => expenseApi.listExpenseCategories(), []);
  const { data, ...query } = useExpenseQuery("categories", load, catalogFailure);
  return { categories: data ?? [], ...query };
}
export function useExpenseSummary({ year, month, category_id, subcategory_id, search }: ExpenseSummaryFilters) {
  const load = useCallback(() => expenseApi.getExpenseMonthlySummary({ year, month, category_id, subcategory_id, search }), [year, month, category_id, subcategory_id, search]);
  const { data: summary, ...query } = useExpenseQuery(JSON.stringify([year, month, category_id, subcategory_id, search]), load, summaryFailure);
  return { summary, ...query };
}
export function useExpenseMovements({ year, month, category_id, subcategory_id, search, state, limit, offset }: ExpenseFilters, enabled: boolean) {
  const load = useCallback(() => expenseApi.listExpenses({ year, month, category_id, subcategory_id, search, state, limit, offset }), [year, month, category_id, subcategory_id, search, state, limit, offset]);
  const { data: result, ...query } = useExpenseQuery(JSON.stringify([year, month, category_id, subcategory_id, search, state, limit, offset]), load, listFailure, enabled);
  return { result, ...query };
}
