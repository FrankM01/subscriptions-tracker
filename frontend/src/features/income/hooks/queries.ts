import { useCallback, useEffect, useState } from "react";
import { ApiError } from "../../../shared/api";
import { incomeApi } from "../api";
import type { IncomeFilters, IncomeSummaryFilters } from "../types";
const message = (error: unknown, fallback: string) => error instanceof ApiError ? error.message : fallback;
const catalogFailure = (error: unknown) => message(error, "No se pudieron cargar las categorías.");
const listFailure = (error: unknown) => message(error, "No se pudieron cargar los ingresos.");

function useIncomeQuery<T>(key: string, load: () => Promise<T>, failure: (error: unknown) => string, enabled = true) {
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

export function useIncomeCategories() {
  const load = useCallback(() => incomeApi.listCategories(), []);
  const { data, ...query } = useIncomeQuery("categories", load, catalogFailure);
  return { categories: data ?? [], ...query };
}
const accountFailure = (error: unknown) => message(error, "No se pudieron cargar las cuentas.");
export function useIncomeAccounts() {
  const load = useCallback(() => incomeApi.listAccounts(), []);
  const { data, ...query } = useIncomeQuery("accounts", load, accountFailure);
  return { accounts: data ?? [], ...query };
}
export function useIncomeMovements({ year, month, category_id, account_id, search, state, limit, offset }: IncomeFilters, enabled = true) {
  const load = useCallback(() => incomeApi.listIncomes({ year, month, category_id, account_id, search, state, limit, offset }), [year, month, category_id, account_id, search, state, limit, offset]);
  const { data: result, ...query } = useIncomeQuery(JSON.stringify([year, month, category_id, account_id, search, state, limit, offset]), load, listFailure, enabled);
  return { result, ...query };
}

const summaryFailure = (error: unknown) => message(error, "No se pudo cargar el análisis de ingresos.");
export function useIncomeSummary({ year, month, category_id, account_id, search }: IncomeSummaryFilters) {
  const load = useCallback(() => incomeApi.getMonthlySummary({ year, month, category_id, account_id, search }), [year, month, category_id, account_id, search]);
  const { data: summary, ...query } = useIncomeQuery(JSON.stringify([year, month, category_id, account_id, search]), load, summaryFailure);
  return { summary, ...query };
}
