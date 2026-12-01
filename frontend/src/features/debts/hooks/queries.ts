import { useCallback, useEffect, useState } from "react";
import { ApiError } from "../../../shared/api";
import { debtApi } from "../api";
import type { Debt, DebtMonthlySummary } from "../types";

const errorMessage = (error: unknown, fallback: string) => error instanceof ApiError ? error.message : fallback;
const listFailure = (error: unknown) => errorMessage(error, "No se pudieron cargar las deudas.");
const detailFailure = (error: unknown) => error instanceof ApiError && (error.status === 404 || error.status === 422)
  ? "No encontramos esta deuda." : errorMessage(error, "No se pudo cargar la deuda.");
const summaryFailure = (error: unknown) => errorMessage(error, "No se pudo cargar el resumen de deudas.");

function useDebtQuery<T>(key: string, load: () => Promise<T>, failure: (error: unknown) => string) {
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{ key: string; revision: number; data: T | null; loading: boolean; error: string }>({
    key, revision, data: null, loading: true, error: "",
  });
  useEffect(() => {
    let active = true;
    setState({ key, revision, data: null, loading: true, error: "" });
    load().then((data) => {
      if (active) setState({ key, revision, data, loading: false, error: "" });
    }).catch((error: unknown) => {
      if (active) setState({ key, revision, data: null, loading: false, error: failure(error) });
    });
    return () => { active = false; };
  }, [key, revision, load, failure]);
  const reload = useCallback(() => setRevision((value) => value + 1), []);
  const current = state.key === key && state.revision === revision;
  return { data: current ? state.data : null, loading: !current || state.loading, error: current ? state.error : "", reload };
}

export function useDebts() {
  const load = useCallback(() => debtApi.listDebts(), []);
  const { data, ...query } = useDebtQuery<Debt[]>("list", load, listFailure);
  return { debts: data ?? [], ...query };
}

export function useDebtDetail(debtId: string) {
  const load = useCallback(() => debtApi.getDebt(debtId), [debtId]);
  const { data, ...query } = useDebtQuery<Debt>(debtId, load, detailFailure);
  return { debt: data, ...query };
}

export function useDebtMonthlySummary(year: number, month: number) {
  const load = useCallback(() => debtApi.getDebtMonthlySummary(year, month), [year, month]);
  const { data, ...query } = useDebtQuery<DebtMonthlySummary>(`${year}-${month}`, load, summaryFailure);
  return { summary: data, ...query };
}
