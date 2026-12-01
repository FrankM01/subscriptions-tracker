import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../../shared/api";
import { incomeApi } from "../api";
import type { IncomeInput, IncomeCategoryUpdateInput } from "../types";
export type ActionResult<T> = { ok: true; data: T } | { ok: false; stale: boolean };
export function useIncomeActions(scope: string) {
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
    createIncome: (input: IncomeInput) => run(() => incomeApi.createIncome(input)),
    updateIncome: (id: string, input: Partial<IncomeInput>) => run(() => incomeApi.updateIncome(id, input)),
    voidIncome: (id: string) => run(() => incomeApi.voidIncome(id)),
    restoreIncome: (id: string) => run(() => incomeApi.restoreIncome(id)),
    createCategory: (name: string) => run(() => incomeApi.createCategory(name)),
    updateCategory: (id: string, input: IncomeCategoryUpdateInput) => run(() => incomeApi.updateCategory(id, input)),
  };
}
