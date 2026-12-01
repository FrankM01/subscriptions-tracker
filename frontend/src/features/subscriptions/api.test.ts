import { afterEach, expect, it, vi } from "vitest";
import * as transport from "../../shared/api";
import { subscriptionApi } from "./api";

afterEach(() => vi.restoreAllMocks());
const paid = { name: "Música", cost: "20.10", billing_cycle: "monthly" as const, renewal_date: "2025-01-31",
  initial_payment: { paid_date: "2025-02-01", paid_amount: "19.90" } };
it.each([
  { name: "list", call: () => subscriptionApi.listSubscriptions(), path: "/subscriptions", init: undefined },
  { name: "summary", call: () => subscriptionApi.getSummary(), path: "/subscriptions/summary", init: undefined },
  { name: "alerts", call: () => subscriptionApi.getAlerts(), path: "/subscriptions/alerts", init: undefined },
  { name: "initial payment", call: () => subscriptionApi.createSubscription(paid), path: "/subscriptions", init: { method: "POST", body: JSON.stringify(paid) } },
  { name: "partial PUT", call: () => subscriptionApi.updateSubscription("music", { name: "Actualizada" }), path: "/subscriptions/music", init: { method: "PUT", body: '{"name":"Actualizada"}' } },
  { name: "delete", call: () => subscriptionApi.deleteSubscription("music"), path: "/subscriptions/music", init: { method: "DELETE" } },
  { name: "history", call: () => subscriptionApi.listRenewals("music"), path: "/subscriptions/music/renewals", init: undefined },
  { name: "confirm expected period", call: () => subscriptionApi.confirmRenewal("music", { scheduled_date: "2025-01-31", paid_date: "2025-02-01", paid_amount: "19.90" }), path: "/subscriptions/music/renewals",
    init: { method: "POST", body: '{"scheduled_date":"2025-01-31","paid_date":"2025-02-01","paid_amount":"19.90"}' } },
  { name: "undo", call: () => subscriptionApi.undoRenewal("music"), path: "/subscriptions/music/renewals/undo", init: { method: "POST" } },
])("preserves the $name contract", async ({ call, path, init }) => {
  const request = vi.spyOn(transport, "request").mockResolvedValue(undefined);
  await call();
  expect(request).toHaveBeenCalledExactlyOnceWith(...(init === undefined ? [path] : [path, init]));
});
