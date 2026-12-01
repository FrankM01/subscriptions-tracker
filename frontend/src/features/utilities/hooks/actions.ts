import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../../shared/api";
import { utilityApi } from "../api";
import type { UtilityInput, UtilityUpdateInput, UtilityEntryInput, UtilityEntryUpdateInput, UtilityPaymentConfirmationInput } from "../types";
export type ActionResult<T> = { ok: true; data: T } | { ok: false; stale: boolean };
export function useUtilityActions(scope: string) {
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
    createUtility: (input: UtilityInput) => run(() => utilityApi.createUtility(input)),
    updateUtility: (id: string, input: UtilityUpdateInput, fallback?: string) => run(() => utilityApi.updateUtility(id, input), fallback),
    createEntry: (id: string, input: UtilityEntryInput) => run(() => utilityApi.createUtilityEntry(id, input)),
    updateEntry: (id: string, entryId: string, input: UtilityEntryUpdateInput) => run(() => utilityApi.updateUtilityEntry(id, entryId, input)),
    confirmPayment: (id: string, entryId: string, input: UtilityPaymentConfirmationInput) => run(() => utilityApi.confirmUtilityPayment(id, entryId, input)),
    undoPayment: (id: string, entryId: string) => run(() => utilityApi.undoUtilityPayment(id, entryId), "No se pudo deshacer el pago."),
  };
}
