import type { Expense, ExpenseCategory, ExpenseMonthlySummary, ExpensePage } from "./types";
export const expenseFixture = (id = "one"): Expense => ({ expense_id: id, description: "Almuerzo", quantity: "1.000", total_amount: "8.00", expense_date: "2025-11-01", category_id: "food", subcategory_id: null, notes: null, is_voided: false });
export const categoryFixture = (): ExpenseCategory => ({ category_id: "food", name: "Alimentación", is_active: true, subcategories: [{ subcategory_id: "drinks", category_id: "food", name: "Bebidas", is_active: true }] });
export const pageFixture = (id = "one"): ExpensePage => ({ items: [expenseFixture(id)], total_count: 1, limit: 50, offset: 0 });
export const summaryFixture = (month = 11): ExpenseMonthlySummary => ({ year: 2025, month, count: 1, total_amount: "8.00", categories: [], subcategories: [], days: [] });
