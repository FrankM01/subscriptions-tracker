import { request } from "../../shared/api";
import type { BillingCycle, Subscription, RenewalEntry, RenewalAlert, Summary, SubscriptionInput, SubscriptionUpdateInput, RenewalConfirmationInput } from "./types";

export const subscriptionApi = {
  listSubscriptions: () => request<Subscription[]>("/subscriptions"),
  getSummary: () => request<Summary>("/subscriptions/summary"),
  getAlerts: () => request<RenewalAlert[]>("/subscriptions/alerts"),
  createSubscription: (input: SubscriptionInput) =>
    request<Subscription>("/subscriptions", { method: "POST", body: JSON.stringify(input) }),
  updateSubscription: (id: string, input: SubscriptionUpdateInput) =>
    request<Subscription>(`/subscriptions/${id}`, { method: "PUT", body: JSON.stringify(input) }),
  deleteSubscription: (id: string) =>
    request<void>(`/subscriptions/${id}`, { method: "DELETE" }),
  listRenewals: (id: string) => request<RenewalEntry[]>(`/subscriptions/${id}/renewals`),
  confirmRenewal: (id: string, input: RenewalConfirmationInput) =>
    request<RenewalEntry>(`/subscriptions/${id}/renewals`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  undoRenewal: (id: string) =>
    request<Subscription>(`/subscriptions/${id}/renewals/undo`, { method: "POST" }),
};
