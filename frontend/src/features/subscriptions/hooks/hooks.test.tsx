import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "../../../shared/api";
import { subscriptionApi } from "../api";
import { subscriptionFixture, renewalFixture } from "../fixtures";
import type { Subscription, RenewalEntry, Summary } from "../types";
import { useSubscriptions, useSubscriptionDetail, useSubscriptionDashboard } from "./queries";
import { useSubscriptionActions, type ActionResult } from "./actions";

function deferred<T>() {
  let resolve!: (value: T) => void; let reject!: (error: Error) => void;
  const promise = new Promise<T>((done, fail) => { resolve = done; reject = fail; });
  return { promise, resolve, reject };
}
afterEach(() => vi.restoreAllMocks());

it("retains list counts during reload and discards superseded responses", async () => {
  const old = deferred<Subscription[]>(); const current = deferred<Subscription[]>();
  vi.spyOn(subscriptionApi, "listSubscriptions").mockResolvedValueOnce([subscriptionFixture()])
    .mockReturnValueOnce(old.promise).mockReturnValueOnce(current.promise);
  const { result } = renderHook(() => useSubscriptions());
  await waitFor(() => expect(result.current.subscriptions).toHaveLength(1));
  act(() => result.current.reload());
  expect(result.current.loading).toBe(true); expect(result.current.subscriptions).toHaveLength(1);
  act(() => result.current.reload());
  await act(async () => current.resolve([subscriptionFixture("new")]));
  await act(async () => old.resolve([subscriptionFixture("old")]));
  expect(result.current.subscriptions[0].subscription_id).toBe("new");
});

it("retries failed list requests", async () => {
  vi.spyOn(subscriptionApi, "listSubscriptions").mockRejectedValueOnce(new ApiError(500, "Lista no disponible"))
    .mockResolvedValueOnce([subscriptionFixture()]);
  const { result } = renderHook(() => useSubscriptions());
  await waitFor(() => expect(result.current.error).toBe("Lista no disponible"));
  act(() => result.current.reload());
  await waitFor(() => expect(result.current.subscriptions).toHaveLength(1));
  expect(result.current.error).toBe("");
});

it("loads matching subscription and history together without an individual GET", async () => {
  const history = deferred<RenewalEntry[]>();
  vi.spyOn(subscriptionApi, "listSubscriptions").mockResolvedValue([subscriptionFixture()]);
  const renewals = vi.spyOn(subscriptionApi, "listRenewals").mockReturnValue(history.promise);
  const { result } = renderHook(() => useSubscriptionDetail("music"));
  expect(result.current.loading).toBe(true); expect(result.current.subscription).toBeNull();
  await act(async () => history.resolve([renewalFixture()]));
  expect(result.current.subscription?.subscription_id).toBe("music");
  expect(result.current.renewals).toEqual([renewalFixture()]); expect(renewals).toHaveBeenCalledWith("music");
});

it.each([404, 422])("keeps the missing detail message for history error %s", async (status) => {
  vi.spyOn(subscriptionApi, "listSubscriptions").mockResolvedValue([subscriptionFixture()]);
  vi.spyOn(subscriptionApi, "listRenewals").mockRejectedValue(new ApiError(status, "Private detail"));
  const { result } = renderHook(() => useSubscriptionDetail("music"));
  await waitFor(() => expect(result.current.error).toBe("No encontramos esta suscripción."));
  expect(result.current.renewals).toEqual([]);
});

it("reports a subscription absent from the list", async () => {
  vi.spyOn(subscriptionApi, "listSubscriptions").mockResolvedValue([]);
  vi.spyOn(subscriptionApi, "listRenewals").mockResolvedValue([]);
  const { result } = renderHook(() => useSubscriptionDetail("missing"));
  await waitFor(() => expect(result.current.error).toBe("No encontramos esta suscripción."));
});

it("ignores history results from a previous route", async () => {
  const old = deferred<RenewalEntry[]>();
  vi.spyOn(subscriptionApi, "listSubscriptions").mockResolvedValue([subscriptionFixture("old"), subscriptionFixture("new")]);
  vi.spyOn(subscriptionApi, "listRenewals").mockReturnValueOnce(old.promise).mockResolvedValueOnce([renewalFixture("new")]);
  const { result, rerender } = renderHook(({ id }) => useSubscriptionDetail(id), { initialProps: { id: "old" } });
  rerender({ id: "new" });
  expect(result.current.subscription).toBeNull();
  await waitFor(() => expect(result.current.subscription?.subscription_id).toBe("new"));
  await act(async () => old.resolve([renewalFixture("old")]));
  expect(result.current.renewals[0].subscription_id).toBe("new");
});

it("loads dashboard estimates, alerts and list as one failure/retry group", async () => {
  const list = vi.spyOn(subscriptionApi, "listSubscriptions").mockResolvedValue([subscriptionFixture()]);
  const alerts = vi.spyOn(subscriptionApi, "getAlerts").mockResolvedValue([]);
  vi.spyOn(subscriptionApi, "getSummary").mockRejectedValueOnce(new ApiError(500, "Panel no disponible"))
    .mockResolvedValueOnce({ total_monthly_cost: "20.10" });
  const { result } = renderHook(() => useSubscriptionDashboard());
  await waitFor(() => expect(result.current.error).toBe("Panel no disponible"));
  expect(result.current.summary).toBeNull(); expect(result.current.subscriptions).toEqual([]);
  act(() => result.current.reload());
  await waitFor(() => expect(result.current.summary?.total_monthly_cost).toBe("20.10"));
  expect(list).toHaveBeenCalledTimes(2); expect(alerts).toHaveBeenCalledTimes(2);
});

it("does not let a superseded dashboard response replace a newer estimate", async () => {
  const old = deferred<Summary>();
  vi.spyOn(subscriptionApi, "listSubscriptions").mockResolvedValue([]);
  vi.spyOn(subscriptionApi, "getAlerts").mockResolvedValue([]);
  vi.spyOn(subscriptionApi, "getSummary").mockReturnValueOnce(old.promise).mockResolvedValueOnce({ total_monthly_cost: "30.00" });
  const { result } = renderHook(() => useSubscriptionDashboard());
  act(() => result.current.reload());
  await waitFor(() => expect(result.current.summary?.total_monthly_cost).toBe("30.00"));
  await act(async () => old.resolve({ total_monthly_cost: "10.00" }));
  expect(result.current.summary?.total_monthly_cost).toBe("30.00");
});

it("distinguishes a successful 204 deletion from failure", async () => {
  vi.spyOn(subscriptionApi, "deleteSubscription").mockResolvedValueOnce(undefined).mockRejectedValueOnce(new ApiError(409, "Conflicto"));
  const { result } = renderHook(() => useSubscriptionActions("music"));
  let success!: ActionResult<void>;
  await act(async () => { success = await result.current.deleteSubscription("music"); });
  expect(success).toEqual({ ok: true, data: undefined });
  await act(async () => { expect(await result.current.deleteSubscription("music")).toEqual({ ok: false, stale: false }); });
  expect(result.current.error).toBe("Conflicto");
});

it("blocks repeated writes to the same subscription while allowing independent rows", async () => {
  const old = deferred<void>(); const other = deferred<void>();
  const remove = vi.spyOn(subscriptionApi, "deleteSubscription").mockReturnValueOnce(old.promise).mockReturnValueOnce(other.promise);
  const { result } = renderHook(() => useSubscriptionActions("catalog"));
  act(() => { void result.current.deleteSubscription("one"); void result.current.deleteSubscription("one"); void result.current.deleteSubscription("two"); });
  expect(remove).toHaveBeenCalledTimes(2); expect(result.current.busyIds).toEqual(new Set(["one", "two"]));
  await act(async () => old.resolve());
  expect(result.current.busyIds).toEqual(new Set(["two"]));
  await act(async () => other.resolve()); expect(result.current.busy).toBe(false);
});

it("preserves payment conflict details and permits retry", async () => {
  vi.spyOn(subscriptionApi, "confirmRenewal").mockRejectedValueOnce(new ApiError(409, "Cambió el período"))
    .mockResolvedValueOnce(renewalFixture());
  const { result } = renderHook(() => useSubscriptionActions("music"));
  await act(async () => { await result.current.confirmRenewal("music", { scheduled_date: "2025-01-31" }); });
  expect(result.current.error).toBe("Cambió el período");
  await act(async () => { expect((await result.current.confirmRenewal("music", { scheduled_date: "2025-01-31" })).ok).toBe(true); });
  expect(result.current.error).toBe("");
});

it("does not deliver a result or error after changing action contexts", async () => {
  const old = deferred<Subscription>(); const current = deferred<Subscription>();
  vi.spyOn(subscriptionApi, "undoRenewal").mockReturnValueOnce(old.promise).mockReturnValueOnce(current.promise);
  const { result, rerender } = renderHook(({ id }) => useSubscriptionActions(id), { initialProps: { id: "old" } });
  let previous!: Promise<ActionResult<Subscription>>;
  act(() => { previous = result.current.undoRenewal("old"); });
  rerender({ id: "new" });
  act(() => { void result.current.undoRenewal("new"); });
  await act(async () => old.reject(new ApiError(409, "Old conflict")));
  await expect(previous).resolves.toEqual({ ok: false, stale: true });
  expect(result.current.error).toBe(""); expect(result.current.busyIds).toEqual(new Set(["new"]));
  await act(async () => current.resolve(subscriptionFixture("new"))); expect(result.current.busy).toBe(false);
});

it("does not return successful callbacks after unmounting", async () => {
  const pending = deferred<void>();
  vi.spyOn(subscriptionApi, "deleteSubscription").mockReturnValue(pending.promise);
  const { result, unmount } = renderHook(() => useSubscriptionActions("music"));
  let action!: Promise<ActionResult<void>>;
  act(() => { action = result.current.deleteSubscription("music"); });
  unmount(); await act(async () => pending.resolve());
  await expect(action).resolves.toEqual({ ok: false, stale: true });
});
