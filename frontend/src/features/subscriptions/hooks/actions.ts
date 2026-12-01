import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../../shared/api";
import { subscriptionApi } from "../api";
import type { RenewalConfirmationInput, SubscriptionInput, SubscriptionUpdateInput } from "../types";

export type ActionResult<T> = { ok: true; data: T } | { ok: false; stale: boolean };

export function useSubscriptionActions(scope: string) {
  const [busyIds, setBusyIds] = useState<Set<string>>(new Set());
  const [error, setError] = useState("");
  const pending = useRef(new Set<string>());
  const generation = useRef(0);
  useEffect(() => {
    const version = ++generation.current;
    pending.current = new Set(); setBusyIds(new Set()); setError("");
    return () => { if (generation.current === version) generation.current++; };
  }, [scope]);

  async function run<T>(id: string, operation: () => Promise<T>, fallback: string): Promise<ActionResult<T>> {
    if (pending.current.has(id)) return { ok: false, stale: true };
    const version = generation.current;
    pending.current.add(id); setBusyIds(new Set(pending.current)); setError("");
    try {
      const data = await operation();
      return generation.current === version ? { ok: true, data } : { ok: false, stale: true };
    } catch (caught: unknown) {
      const stale = generation.current !== version;
      if (!stale) setError(caught instanceof ApiError ? caught.message : fallback);
      return { ok: false, stale };
    } finally {
      if (generation.current === version) {
        pending.current.delete(id); setBusyIds(new Set(pending.current));
      }
    }
  }

  return {
    busy: busyIds.size > 0, busyIds, error, setError,
    createSubscription: (input: SubscriptionInput) => run("create", () => subscriptionApi.createSubscription(input), "No se pudo guardar la suscripción."),
    updateSubscription: (id: string, input: SubscriptionUpdateInput, fallback = "No se pudo guardar la suscripción.") =>
      run(id, () => subscriptionApi.updateSubscription(id, input), fallback),
    deleteSubscription: (id: string) => run(id, () => subscriptionApi.deleteSubscription(id), "No se pudo eliminar la suscripción."),
    confirmRenewal: (id: string, input: RenewalConfirmationInput) => run(id, () => subscriptionApi.confirmRenewal(id, input), "No se pudo registrar el cobro."),
    undoRenewal: (id: string) => run(id, () => subscriptionApi.undoRenewal(id), "No se pudo deshacer el cobro."),
  };
}
