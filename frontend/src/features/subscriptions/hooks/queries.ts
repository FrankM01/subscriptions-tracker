import { useCallback, useEffect, useState } from "react";
import { ApiError } from "../../../shared/api";
import { subscriptionApi } from "../api";
import type { Subscription } from "../types";

const message = (error: unknown, fallback: string) => error instanceof ApiError ? error.message : fallback;
const listFailure = (error: unknown) => message(error, "No se pudo cargar la lista.");
const detailFailure = (error: unknown) => error instanceof ApiError && (error.status === 404 || error.status === 422)
  ? "No encontramos esta suscripción." : message(error, "No se pudo cargar el detalle.");
const dashboardFailure = (error: unknown) => message(error, "No se pudo cargar el panel.");

function useSubscriptionQuery<T>(key: string, load: () => Promise<T>, failure: (error: unknown) => string, keepData = false) {
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{ key: string; revision: number; data: T | null; loading: boolean; error: string }>({
    key, revision, data: null, loading: true, error: "",
  });
  useEffect(() => {
    let active = true;
    setState((previous) => ({ key, revision, data: keepData && previous.key === key ? previous.data : null, loading: true, error: "" }));
    load().then((data) => {
      if (active) setState({ key, revision, data, loading: false, error: "" });
    }).catch((error: unknown) => {
      if (active) setState((previous) => ({ key, revision, data: keepData && previous.key === key ? previous.data : null, loading: false, error: failure(error) }));
    });
    return () => { active = false; };
  }, [key, revision, load, failure, keepData]);
  const reload = useCallback(() => setRevision((value) => value + 1), []);
  const current = state.key === key && state.revision === revision;
  return { data: current || keepData && state.key === key ? state.data : null, loading: !current || state.loading, error: current ? state.error : "", reload };
}

export function useSubscriptions() {
  const load = useCallback(() => subscriptionApi.listSubscriptions(), []);
  const { data, ...query } = useSubscriptionQuery<Subscription[]>("list", load, listFailure, true);
  return { subscriptions: data ?? [], ...query };
}

export function useSubscriptionDetail(subscriptionId: string) {
  const load = useCallback(async () => {
    const [subscriptions, renewals] = await Promise.all([
      subscriptionApi.listSubscriptions(), subscriptionApi.listRenewals(subscriptionId),
    ]);
    const subscription = subscriptions.find((item) => item.subscription_id === subscriptionId);
    if (!subscription) throw new ApiError(404, "No encontramos esta suscripción.");
    return { subscription, renewals };
  }, [subscriptionId]);
  const { data, ...query } = useSubscriptionQuery(subscriptionId, load, detailFailure);
  return { subscription: data?.subscription ?? null, renewals: data?.renewals ?? [], ...query };
}

export function useSubscriptionDashboard() {
  const load = useCallback(async () => {
    const [summary, alerts, subscriptions] = await Promise.all([
      subscriptionApi.getSummary(), subscriptionApi.getAlerts(), subscriptionApi.listSubscriptions(),
    ]);
    return { summary, alerts, subscriptions };
  }, []);
  const { data, ...query } = useSubscriptionQuery("dashboard", load, dashboardFailure);
  return { summary: data?.summary ?? null, alerts: data?.alerts ?? [],
    subscriptions: data?.subscriptions ?? [], ...query };
}

export type SubscriptionDashboardState = ReturnType<typeof useSubscriptionDashboard>;
