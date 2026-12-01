import { afterEach, expect, it, vi } from "vitest";
import { debtApi } from "./api";
import * as transport from "../../shared/api";

const input = { name: "Estudios", creditor: "Ana", installment_amount: "20.10", total_installments: 6,
  previously_paid_installments: 6, first_due_date: null, notes: null };
afterEach(() => vi.restoreAllMocks());

it.each([
  { name: "list", call: () => debtApi.listDebts(), path: "/debts", init: undefined },
  { name: "detail", call: () => debtApi.getDebt("loan"), path: "/debts/loan", init: undefined },
  { name: "create", call: () => debtApi.createDebt(input), path: "/debts", init: { method: "POST", body: JSON.stringify(input) } },
  { name: "update", call: () => debtApi.updateDebt("loan", { notes: null, is_active: false }), path: "/debts/loan",
    init: { method: "PATCH", body: '{"notes":null,"is_active":false}' } },
  { name: "confirm", call: () => debtApi.confirmDebtPayment("loan", "quota2", "2025-01-01"), path: "/debts/loan/installments/quota2/confirm",
    init: { method: "POST", body: '{"paid_date":"2025-01-01"}' } },
  { name: "correct", call: () => debtApi.correctDebtPayment("loan", "quota2", "2025-01-02"), path: "/debts/loan/installments/quota2",
    init: { method: "PATCH", body: '{"paid_date":"2025-01-02"}' } },
  { name: "undo", call: () => debtApi.undoDebtPayment("loan", "quota2"), path: "/debts/loan/installments/quota2/undo", init: { method: "POST" } },
  { name: "monthly summary", call: () => debtApi.getDebtMonthlySummary(2025, 11), path: "/debts/summary?year=2025&month=11", init: undefined },
])("preserves the $name HTTP contract through shared transport", async ({ call, path, init }) => {
  const request = vi.spyOn(transport, "request").mockResolvedValue({ saved: true });
  await expect(call()).resolves.toEqual({ saved: true });
  expect(request).toHaveBeenCalledExactlyOnceWith(...(init === undefined ? [path] : [path, init]));
});
