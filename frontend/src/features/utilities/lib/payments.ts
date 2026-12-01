// Transitional type import until A10 moves utility contracts.
import type { UtilityEntry } from "../../../types";

export function entryPeriod(entry: Pick<UtilityEntry, "year" | "month">): string {
  return `${entry.year}-${String(entry.month).padStart(2, "0")}`;
}

export function latestUtilityPayment(entries: UtilityEntry[]): UtilityEntry | undefined {
  return entries.filter((entry) => entry.paid_date !== null)
    .sort((a, b) => b.paid_date!.localeCompare(a.paid_date!) || entryPeriod(b).localeCompare(entryPeriod(a)))[0];
}
