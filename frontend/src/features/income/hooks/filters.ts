import { useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import { todayInLima } from "../../../shared/lib/format";
import { parsePeriod } from "../../../shared/lib/periods";
import type { IncomeFilters } from "../types";

export const PAGE_SIZE = 50;
export function useIncomeFilters() {
  const [params, setParams] = useSearchParams();
  const currentPeriod = todayInLima().slice(0, 7);
  const candidate = params.get("period") ?? "";
  const period = parsePeriod(candidate) && candidate <= currentPeriod ? candidate : currentPeriod;
  const analysis = params.get("view") === "analysis";
  const categoryId = params.get("category_id") ?? "";
  const accountId = params.get("account_id") ?? "";
  const search = params.get("search") ?? "";
  const state = params.get("state") === "voided" ? "voided" : params.get("state") === "all" ? "all" : "active";
  const pageNumber = Number(params.get("page") ?? 1);
  const page = Number.isSafeInteger(pageNumber) && pageNumber > 0 && pageNumber <= 1000000 ? pageNumber : 1;
  function changeFilters(fields: Record<string, string>) {
    setParams((current) => {
      const next = new URLSearchParams(current); next.delete("page");
      Object.entries(fields).forEach(([key, value]) => { if (value) next.set(key, value); else next.delete(key); });
      return next;
    });
  }
  const setPage = useCallback((value: number, replace = false) => {
    setParams((current) => { const next = new URLSearchParams(current); next.set("page", String(value)); return next; }, { replace });
  }, [setParams]);
  return { scope: params.toString(), period, analysis, categoryId, accountId, search, state, page, setParams, changeFilters, setPage,
    clearFilters: () => setParams(analysis ? { period, view: "analysis" } : { period }),
    summaryFilters: { ...parsePeriod(period)!, category_id: categoryId || undefined, account_id: accountId || undefined, search },
    listFilters: { ...parsePeriod(period)!, category_id: categoryId || undefined, account_id: accountId || undefined,
      search, state, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE } satisfies IncomeFilters,
  };
}
