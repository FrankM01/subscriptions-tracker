import type { Subscription, RenewalEntry } from "./types";

export function subscriptionFixture(id = "music", changes: Partial<Subscription> = {}): Subscription {
  return { subscription_id: id, name: "Música", cost: "20.10", billing_cycle: "monthly",
    renewal_date: "2025-01-31", is_active: true, ...changes };
}
export function renewalFixture(id = "music"): RenewalEntry {
  return { renewal_id: 1, subscription_id: id, scheduled_date: "2025-01-31", paid_date: "2025-02-01", paid_amount: "19.90" };
}
