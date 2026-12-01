import { request } from "../../shared/api";
export interface BalanceSummary {
  year: number; month: number; start_date: string; end_date: string;
  income_amount: string; subscriptions_amount: string; utilities_amount: string;
  expenses_amount: string; debts_amount: string; outflow_amount: string; available_amount: string;
}
export const balanceApi = {
  summary: (year: number, month: number) => request<BalanceSummary>(`/balance/summary?year=${year}&month=${month}`),
};
