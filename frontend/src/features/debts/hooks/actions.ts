import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../../shared/api";
import { debtApi } from "../api";
import type { DebtInput, DebtUpdateInput } from "../types";

const SAVE_ERROR = "No se pudo guardar. Intenta nuevamente.";

export function useDebtActions(scope: string) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  const generation = useRef(0);
  useEffect(() => {
    const version = ++generation.current;
    pending.current = false; setBusy(false); setError("");
    return () => {
      if (generation.current === version) generation.current++;
      pending.current = false;
    };
  }, [scope]);

  async function run<T>(operation: () => Promise<T>, fallback: string): Promise<T | null> {
    if (pending.current) return null;
    const version = generation.current;
    pending.current = true; setBusy(true); setError("");
    try {
      const result = await operation();
      return generation.current === version ? result : null;
    } catch (caught: unknown) {
      if (generation.current === version) setError(caught instanceof ApiError ? caught.message : fallback);
      return null;
    } finally {
      if (generation.current === version) { pending.current = false; setBusy(false); }
    }
  }

  return {
    busy, error, setError,
    createDebt: (input: DebtInput) => run(() => debtApi.createDebt(input), SAVE_ERROR),
    updateDebt: (id: string, input: DebtUpdateInput, fallback = SAVE_ERROR) => run(() => debtApi.updateDebt(id, input), fallback),
    confirmDebtPayment: (id: string, installmentId: string, paidDate: string) =>
      run(() => debtApi.confirmDebtPayment(id, installmentId, paidDate), SAVE_ERROR),
    correctDebtPayment: (id: string, installmentId: string, paidDate: string) =>
      run(() => debtApi.correctDebtPayment(id, installmentId, paidDate), SAVE_ERROR),
    undoDebtPayment: (id: string, installmentId: string) =>
      run(() => debtApi.undoDebtPayment(id, installmentId), "No se pudo deshacer el pago."),
  };
}
