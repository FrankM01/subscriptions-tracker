import { useCallback, useEffect, useState } from "react";
import { ApiError } from "../../../shared/api";
import { todayInLima } from "../../../shared/lib/format";
import { parsePeriod } from "../../../shared/lib/periods";
import { utilityApi } from "../api";
import { entryPeriod, latestUtilityPayment } from "../lib/payments";
import type { UtilityEntry } from "../types";
const message = (error: unknown, fallback: string) => error instanceof ApiError ? error.message : fallback;
const catalogFailure = (error: unknown) => message(error, "No se pudieron cargar los servicios.");
const detailFailure = (error: unknown) => error instanceof ApiError && (error.status === 404 || error.status === 422)
  ? "No encontramos este servicio." : message(error, "No se pudo cargar el servicio.");
const summaryFailure = (error: unknown) => message(error, "No se pudo cargar el resumen de servicios.");
function useUtilityQuery<T>(key: string, load: () => Promise<T>, failure: (error: unknown) => string) {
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

export function useUtilityCatalog(period: string) {
  const load = useCallback(async () => {
    const { year, month } = parsePeriod(period)!;
    const [utilities, summary] = await Promise.all([utilityApi.listUtilities(), utilityApi.getUtilityMonthlySummary(year, month)]);
    const entries = await Promise.all(utilities.map(async (utility) => [utility.utility_id, await utilityApi.listUtilityEntries(utility.utility_id)] as const));
    return { utilities, summary, histories: Object.fromEntries(entries) as Record<string, UtilityEntry[]> };
  }, [period]);
  const { data, ...query } = useUtilityQuery(period, load, catalogFailure);
  return { utilities: data?.utilities ?? [], histories: data?.histories ?? {}, summary: data?.summary ?? null, ...query };
}
export function useUtilityDetail(utilityId: string) {
  const load = useCallback(async () => {
    const [utility, history] = await Promise.all([utilityApi.getUtility(utilityId), utilityApi.listUtilityEntries(utilityId)]);
    return { utility, history };
  }, [utilityId]);
  const { data, ...query } = useUtilityQuery(utilityId, load, detailFailure);
  return { utility: data?.utility ?? null, history: data?.history ?? [], ...query };
}
export function useUtilitySummary(period: string) {
  const load = useCallback(() => {
    const { year, month } = parsePeriod(period)!;
    return utilityApi.getUtilityMonthlySummary(year, month);
  }, [period]);
  const { data: summary, ...query } = useUtilityQuery(period, load, summaryFailure);
  return { summary, ...query };
}
export function useUtilityPeriod(value: string | null) {
  return parsePeriod(value) ? value! : todayInLima().slice(0, 7);
}

type UtilityFilter = "all" | "pending" | "paid" | "missing";
export function useUtilityMonth(period: string) {
  const query = useUtilityCatalog(period);
  const [filter, setFilter] = useState<UtilityFilter>("all");
  const rows = query.utilities.map((utility) => {
    const history = query.histories[utility.utility_id] ?? [];
    return { utility, current: history.find((entry) => entryPeriod(entry) === period), lastPayment: latestUtilityPayment(history) };
  }).filter(({ current }) => filter === "all" || (filter === "missing" ? !current : current?.status === filter));
  return { ...query, rows, filter, setFilter };
}
