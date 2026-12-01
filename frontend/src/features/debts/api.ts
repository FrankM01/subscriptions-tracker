import { request } from "../../shared/api";
import type { Debt, DebtInput, DebtUpdateInput, DebtInstallment, DebtMonthlySummary } from "./types";

export const debtApi = {
  getDebtMonthlySummary: (year: number, month: number) =>
    request<DebtMonthlySummary>(`/debts/summary?${new URLSearchParams({ year: String(year), month: String(month) })}`),
  listDebts: () => request<Debt[]>("/debts"),
  getDebt: (id: string) => request<Debt>(`/debts/${id}`),
  createDebt: (input: DebtInput) =>
    request<Debt>("/debts", { method: "POST", body: JSON.stringify(input) }),
  updateDebt: (id: string, input: DebtUpdateInput) =>
    request<Debt>(`/debts/${id}`, { method: "PATCH", body: JSON.stringify(input) }),
  confirmDebtPayment: (id: string, installmentId: string, paidDate: string) =>
    request<DebtInstallment>(`/debts/${id}/installments/${installmentId}/confirm`, { method: "POST", body: JSON.stringify({ paid_date: paidDate }) }),
  correctDebtPayment: (id: string, installmentId: string, paidDate: string) =>
    request<DebtInstallment>(`/debts/${id}/installments/${installmentId}`, { method: "PATCH", body: JSON.stringify({ paid_date: paidDate }) }),
  undoDebtPayment: (id: string, installmentId: string) =>
    request<DebtInstallment>(`/debts/${id}/installments/${installmentId}/undo`, { method: "POST" }),
};
