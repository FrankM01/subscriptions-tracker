import { afterEach, expect, it, vi } from "vitest";
import * as transport from "../../shared/api";
import { expenseApi } from "./api";
afterEach(() => vi.restoreAllMocks());
const input = { description: "Bebidas", quantity: "2", total_amount: "6.00", expense_date: "2025-11-02", category_id: "food", subcategory_id: null, notes: null };
it.each([
  { name: "summary filters", call: () => expenseApi.getExpenseMonthlySummary({ year: 2025, month: 11, category_id: "food", subcategory_id: "drinks", search: "café & pan" }), path: "/expenses/summary?year=2025&month=11&category_id=food&subcategory_id=drinks&search=caf%C3%A9+%26+pan" },
  { name: "empty summary filters", call: () => expenseApi.getExpenseMonthlySummary({ year: 2025, month: 11, category_id: "", search: "" }), path: "/expenses/summary?year=2025&month=11" },
  { name: "catalog", call: () => expenseApi.listExpenseCategories(), path: "/expense-categories" },
  { name: "new category", call: () => expenseApi.createExpenseCategory("Salud"), path: "/expense-categories", init: { method: "POST", body: '{"name":"Salud"}' } },
  { name: "archive category", call: () => expenseApi.updateExpenseCategory("food", { is_active: false }), path: "/expense-categories/food", init: { method: "PATCH", body: '{"is_active":false}' } },
  { name: "new child", call: () => expenseApi.createExpenseSubcategory("food", "Bebidas"), path: "/expense-categories/food/subcategories", init: { method: "POST", body: '{"name":"Bebidas"}' } },
  { name: "rename child", call: () => expenseApi.updateExpenseSubcategory("food", "drinks", { name: "Agua" }), path: "/expense-categories/food/subcategories/drinks", init: { method: "PATCH", body: '{"name":"Agua"}' } },
  { name: "pagination and state", call: () => expenseApi.listExpenses({ year: 2025, month: 11, category_id: "", subcategory_id: undefined, search: "café", state: "voided", limit: 50, offset: 0 }), path: "/expenses?year=2025&month=11&search=caf%C3%A9&state=voided&limit=50&offset=0" },
  { name: "new expense", call: () => expenseApi.createExpense(input), path: "/expenses", init: { method: "POST", body: JSON.stringify(input) } },
  { name: "partial correction", call: () => expenseApi.updateExpense("one", { notes: null, subcategory_id: null }), path: "/expenses/one", init: { method: "PATCH", body: '{"notes":null,"subcategory_id":null}' } },
  { name: "void", call: () => expenseApi.voidExpense("one"), path: "/expenses/one/void", init: { method: "POST" } },
  { name: "restore", call: () => expenseApi.restoreExpense("one"), path: "/expenses/one/restore", init: { method: "POST" } },
])("preserves the $name contract", async ({ call, path, init }) => {
  const request = vi.spyOn(transport, "request").mockResolvedValue(undefined);
  await call();
  expect(request).toHaveBeenCalledExactlyOnceWith(...(init === undefined ? [path] : [path, init]));
});
