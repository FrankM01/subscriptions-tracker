export interface IncomeCategory { category_id: string; name: string; is_active: boolean }
export interface IncomeAccount { account_id: string; name: string }
export interface IncomeInput {
  amount: string;
  received_date: string;
  category_id: string;
  account_id: string;
  source: string | null;
  notes: string | null;
}
export interface Income extends IncomeInput { income_id: string; is_voided: boolean }
export interface IncomeFilters {
  year: number;
  month: number;
  category_id?: string;
  account_id?: string;
  search?: string;
  state?: "active" | "voided" | "all";
  limit?: number;
  offset?: number;
}
export interface IncomePage { items: Income[]; total_count: number; limit: number; offset: number }
export interface IncomeCategoryUpdateInput { name?: string; is_active?: boolean }

export type IncomeSummaryFilters = Pick<IncomeFilters, "year" | "month" | "category_id" | "account_id" | "search">;
export interface IncomeCategoryTotal { category_id: string; category_name: string; count: number; total_amount: string }
export interface IncomeAccountTotal { account_id: string; account_name: string; count: number; total_amount: string }
export interface IncomeDayTotal { received_date: string; count: number; total_amount: string; cumulative_amount: string }
export interface IncomeComparison {
  current_start: string;
  current_end: string;
  previous_start: string | null;
  previous_end: string | null;
  current_amount: string;
  previous_amount: string | null;
  difference_amount: string | null;
  percentage_change: string | null;
}
export interface IncomeMonthlySummary {
  year: number;
  month: number;
  count: number;
  total_amount: string;
  categories: IncomeCategoryTotal[];
  accounts: IncomeAccountTotal[];
  days: IncomeDayTotal[];
  comparison: IncomeComparison;
}
