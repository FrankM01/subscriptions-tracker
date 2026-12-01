import type { Debt } from "./types";

export function debtFixture(debtId = "loan", changes: Partial<Debt> = {}): Debt {
  return {
    debt_id: debtId, name: "Préstamo estudios", creditor: "Ana", installment_amount: "100.00",
    total_installments: 6, previously_paid_installments: 1, first_due_date: "2025-01-13",
    notes: null, is_active: true, paid_installments: 1, pending_installments: 5,
    remaining_balance: "500.00", next_due_date: "2025-01-13", overdue_installments: 5,
    status: "pending", schedule_editable: true, installments: [{
      installment_id: "quota2", debt_id: debtId, number: 2, amount: "100.00",
      due_date: "2025-01-13", paid_date: null, status: "pending",
    }], ...changes,
  };
}
