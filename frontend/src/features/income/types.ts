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
