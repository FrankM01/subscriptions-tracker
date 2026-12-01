import { afterEach, expect, it, vi } from "vitest";
import * as transport from "../../shared/api";
import { utilityApi } from "./api";
afterEach(() => vi.restoreAllMocks());
const input = { year: 2025, month: 11, amount: "45.10", paid_date: "2025-12-02", notes: null };
it.each([
  { name: "catalog", call: () => utilityApi.listUtilities(), path: "/utilities" },
  { name: "active filter", call: () => utilityApi.listUtilities(false), path: "/utilities?is_active=false" },
  { name: "detail", call: () => utilityApi.getUtility("light"), path: "/utilities/light" },
  { name: "create", call: () => utilityApi.createUtility({ name: "Luz", provider: null }), path: "/utilities", init: { method: "POST", body: '{"name":"Luz","provider":null}' } },
  { name: "archive", call: () => utilityApi.updateUtility("light", { is_active: false }), path: "/utilities/light", init: { method: "PATCH", body: '{"is_active":false}' } },
  { name: "history", call: () => utilityApi.listUtilityEntries("light"), path: "/utilities/light/entries" },
  { name: "historical payment", call: () => utilityApi.createUtilityEntry("light", input), path: "/utilities/light/entries", init: { method: "POST", body: JSON.stringify(input) } },
  { name: "clear optional fields", call: () => utilityApi.updateUtilityEntry("light", "entry", { due_date: null, notes: null }), path: "/utilities/light/entries/entry", init: { method: "PATCH", body: '{"due_date":null,"notes":null}' } },
  { name: "confirm", call: () => utilityApi.confirmUtilityPayment("light", "entry", { amount: "42.00", paid_date: "2025-12-02" }), path: "/utilities/light/entries/entry/confirm", init: { method: "POST", body: '{"amount":"42.00","paid_date":"2025-12-02"}' } },
  { name: "default confirmation", call: () => utilityApi.confirmUtilityPayment("light", "entry"), path: "/utilities/light/entries/entry/confirm", init: { method: "POST", body: '{}' } },
  { name: "undo", call: () => utilityApi.undoUtilityPayment("light", "entry"), path: "/utilities/light/entries/entry/undo", init: { method: "POST" } },
  { name: "summary", call: () => utilityApi.getUtilityMonthlySummary(2025, 11), path: "/utilities/summary?year=2025&month=11" },
])("preserves $name contract", async ({ call, path, init }) => {
  const request = vi.spyOn(transport, "request").mockResolvedValue(undefined);
  await call();
  expect(request).toHaveBeenCalledExactlyOnceWith(...(init === undefined ? [path] : [path, init]));
});
