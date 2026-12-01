import { request } from "../../shared/api";
import type { Income, IncomeAccount, IncomeCategory, IncomeCategoryUpdateInput, IncomeFilters, IncomeInput, IncomePage, IncomeMonthlySummary, IncomeSummaryFilters } from "./types";

export const incomeApi = {
  getMonthlySummary: (filters: IncomeSummaryFilters) => {
    const params = new URLSearchParams({ year: String(filters.year), month: String(filters.month) });
    for (const key of ["category_id", "account_id", "search"] as const) {
      if (filters[key]) params.set(key, filters[key]);
    }
    return request<IncomeMonthlySummary>(`/incomes/summary?${params}`);
  },
  listAccounts: () => request<IncomeAccount[]>("/income-accounts"),
  listCategories: () => request<IncomeCategory[]>("/income-categories"),
  createCategory: (name: string) => request<IncomeCategory>("/income-categories", { method: "POST", body: JSON.stringify({ name }) }),
  updateCategory: (id: string, input: IncomeCategoryUpdateInput) => request<IncomeCategory>(`/income-categories/${id}`, { method: "PATCH", body: JSON.stringify(input) }),
  listIncomes: (filters: IncomeFilters) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => { if (value !== undefined && value !== "") params.set(key, String(value)); });
    return request<IncomePage>(`/incomes?${params}`);
  },
  createIncome: (input: IncomeInput) => request<Income>("/incomes", { method: "POST", body: JSON.stringify(input) }),
  updateIncome: (id: string, input: Partial<IncomeInput>) => request<Income>(`/incomes/${id}`, { method: "PATCH", body: JSON.stringify(input) }),
  voidIncome: (id: string) => request<Income>(`/incomes/${id}/void`, { method: "POST" }),
  restoreIncome: (id: string) => request<Income>(`/incomes/${id}/restore`, { method: "POST" }),
};
