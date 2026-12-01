// Transitional type exports until A12.
export type { BillingCycle, Subscription, RenewalEntry, RenewalAlert, Summary, SubscriptionInput, SubscriptionUpdateInput, RenewalConfirmationInput } from "./features/subscriptions";

export type { Utility, UtilityInput, UtilityUpdateInput, UtilityEntry, UtilityEntryInput, UtilityEntryUpdateInput, UtilityPaymentConfirmationInput, UtilityMonthlySummary } from "./features/utilities";

// Transitional type exports until A12.
export type { DebtInput, DebtInstallment, Debt, DebtUpdateInput, DebtMonthlySummary } from "./features/debts";

export interface ExpenseSubcategory {
  subcategory_id: string;
  category_id: string;
  name: string;
  is_active: boolean;
}

export interface ExpenseCategory {
  category_id: string;
  name: string;
  is_active: boolean;
  subcategories: ExpenseSubcategory[];
}

export interface ExpenseInput {
  description: string;
  quantity: string;
  total_amount: string;
  expense_date: string;
  category_id: string;
  subcategory_id: string | null;
  notes: string | null;
}

export interface Expense extends ExpenseInput {
  expense_id: string;
  is_voided: boolean;
}

export interface ExpenseFilters {
  year: number;
  month: number;
  category_id?: string;
  subcategory_id?: string;
  search?: string;
  state?: "active" | "voided" | "all";
  limit?: number;
  offset?: number;
}

export interface ExpensePage {
  items: Expense[];
  total_count: number;
  limit: number;
  offset: number;
}

export interface ExpenseCategoryUpdateInput {
  name?: string;
  is_active?: boolean;
}

export type ExpenseSummaryFilters = Pick<ExpenseFilters, "year" | "month" | "category_id" | "subcategory_id" | "search">;

export interface ExpenseGroupTotal {
  category_id: string;
  category_name: string;
  subcategory_id: string | null;
  subcategory_name: string | null;
  count: number;
  total_amount: string;
}

export interface ExpenseDayTotal {
  expense_date: string;
  count: number;
  total_amount: string;
  cumulative_amount: string;
}

export interface ExpenseMonthlySummary {
  year: number;
  month: number;
  count: number;
  total_amount: string;
  categories: ExpenseGroupTotal[];
  subcategories: ExpenseGroupTotal[];
  days: ExpenseDayTotal[];
}
