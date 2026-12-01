import { utilityApi } from "./features/utilities";
import { subscriptionApi } from "./features/subscriptions";
import { debtApi } from "./features/debts";
import type {
  ExpenseMonthlySummary, ExpenseSummaryFilters, Expense, ExpenseInput, ExpenseFilters, ExpensePage, ExpenseCategory, ExpenseSubcategory, ExpenseCategoryUpdateInput,
} from "./types";
import { request } from "./shared/api";
export { ApiError } from "./shared/api";

export const api = {
  getExpenseMonthlySummary: (filters: ExpenseSummaryFilters) => {
    const params = new URLSearchParams({ year: String(filters.year), month: String(filters.month) });
    for (const key of ["category_id", "subcategory_id", "search"] as const) {
      if (filters[key]) params.set(key, filters[key]);
    }
    return request<ExpenseMonthlySummary>(`/expenses/summary?${params}`);
  },
  listExpenseCategories: () => request<ExpenseCategory[]>("/expense-categories"),
  createExpenseCategory: (name: string) =>
    request<Omit<ExpenseCategory, "subcategories">>("/expense-categories", { method: "POST", body: JSON.stringify({ name }) }),
  updateExpenseCategory: (id: string, input: ExpenseCategoryUpdateInput) =>
    request<Omit<ExpenseCategory, "subcategories">>(`/expense-categories/${id}`, { method: "PATCH", body: JSON.stringify(input) }),
  createExpenseSubcategory: (categoryId: string, name: string) =>
    request<ExpenseSubcategory>(`/expense-categories/${categoryId}/subcategories`, { method: "POST", body: JSON.stringify({ name }) }),
  updateExpenseSubcategory: (categoryId: string, id: string, input: ExpenseCategoryUpdateInput) =>
    request<ExpenseSubcategory>(`/expense-categories/${categoryId}/subcategories/${id}`, { method: "PATCH", body: JSON.stringify(input) }),
  listExpenses: (filters: ExpenseFilters) => {
    const params = new URLSearchParams();
    Object.entries(filters).forEach(([key, value]) => { if (value !== undefined && value !== "") params.set(key, String(value)); });
    return request<ExpensePage>(`/expenses?${params}`);
  },
  createExpense: (input: ExpenseInput) =>
    request<Expense>("/expenses", { method: "POST", body: JSON.stringify(input) }),
  updateExpense: (id: string, input: Partial<ExpenseInput>) =>
    request<Expense>(`/expenses/${id}`, { method: "PATCH", body: JSON.stringify(input) }),
  voidExpense: (id: string) => request<Expense>(`/expenses/${id}/void`, { method: "POST" }),
  restoreExpense: (id: string) => request<Expense>(`/expenses/${id}/restore`, { method: "POST" }),
  // Transitional API surface until A12.
  ...debtApi,
  ...subscriptionApi,
  ...utilityApi,
};
