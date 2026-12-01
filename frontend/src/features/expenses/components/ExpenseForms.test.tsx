import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "../../../shared/api";
import { expenseApi } from "../api";
import { categoryFixture, expenseFixture } from "../fixtures";
import type { Expense } from "../types";
import { ExpenseForm, ExpenseCategoryForm } from "./ExpenseForms";
afterEach(() => { cleanup(); vi.restoreAllMocks(); });
it("keeps correction drafts and original archived classification after conflict", async () => {
  const category = { ...categoryFixture(), is_active: false };
  const update = vi.spyOn(expenseApi, "updateExpense").mockRejectedValueOnce(new ApiError(409, "Conflicto")).mockResolvedValueOnce(expenseFixture());
  const saved = vi.fn(); render(<ExpenseForm expense={expenseFixture()} categories={[category]} onCancel={vi.fn()} onSaved={saved} />);
  const amount = screen.getByLabelText("Importe total (S/)");
  await userEvent.clear(amount); await userEvent.type(amount, "9,50");
  await userEvent.click(screen.getByRole("button", { name: "Guardar gasto" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Conflicto"); expect(amount).toHaveValue("9,50"); expect(saved).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Guardar gasto" }));
  expect(update).toHaveBeenLastCalledWith("one", expect.objectContaining({ total_amount: "9.50", category_id: "food", subcategory_id: null })); expect(saved).toHaveBeenCalledTimes(1);
});
it("does not allow a newly archived classification when changing original assignment", async () => {
  const update = vi.spyOn(expenseApi, "updateExpense");
  const { rerender } = render(<ExpenseForm expense={expenseFixture()} categories={[categoryFixture()]} onCancel={vi.fn()} onSaved={vi.fn()} />);
  await userEvent.selectOptions(screen.getByLabelText("Subcategoría del gasto (opcional)"), "drinks");
  rerender(<ExpenseForm expense={expenseFixture()} categories={[{ ...categoryFixture(), subcategories: [{ ...categoryFixture().subcategories[0], is_active: false }] }]} onCancel={vi.fn()} onSaved={vi.fn()} />);
  await userEvent.click(screen.getByRole("button", { name: "Guardar gasto" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("disponibles"); expect(update).not.toHaveBeenCalled();
});
it("does not deliver an expense callback after leaving the editor", async () => {
  let finish!: (value: Expense) => void;
  vi.spyOn(expenseApi, "updateExpense").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
  const saved = vi.fn(); const { unmount } = render(<ExpenseForm expense={expenseFixture()} categories={[categoryFixture()]} onCancel={vi.fn()} onSaved={saved} />);
  await userEvent.click(screen.getByRole("button", { name: "Guardar gasto" }));
  unmount(); await act(async () => finish(expenseFixture())); expect(saved).not.toHaveBeenCalled();
});
it("normalizes category names, blocks same-tick submissions and retains conflict drafts", async () => {
  let fail!: (error: Error) => void;
  const create = vi.spyOn(expenseApi, "createExpenseCategory").mockReturnValue(new Promise((_, reject) => { fail = reject; }));
  const saved = vi.fn(); render(<ExpenseCategoryForm onCancel={vi.fn()} onSaved={saved} />);
  await userEvent.type(screen.getByLabelText("Nombre"), "  Salud   familiar ");
  const form = screen.getByRole("region", { name: "Nueva categoría" }).querySelector("form")!;
  act(() => { fireEvent.submit(form); fireEvent.submit(form); });
  expect(create).toHaveBeenCalledExactlyOnceWith("Salud familiar");
  await act(async () => fail(new ApiError(409, "Nombre duplicado")));
  expect(screen.getByRole("alert")).toHaveTextContent("Nombre duplicado"); expect(screen.getByLabelText("Nombre")).toHaveValue("  Salud   familiar "); expect(saved).not.toHaveBeenCalled();
});
it("does not rename a new child with the result of an unmounted category editor", async () => {
  let finish!: (value: Omit<ReturnType<typeof categoryFixture>, "subcategories">) => void;
  vi.spyOn(expenseApi, "createExpenseCategory").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
  const saved = vi.fn(); const { unmount } = render(<ExpenseCategoryForm onCancel={vi.fn()} onSaved={saved} />);
  await userEvent.type(screen.getByLabelText("Nombre"), "Salud");
  await userEvent.click(screen.getByRole("button", { name: "Guardar nombre" }));
  unmount(); await act(async () => finish(categoryFixture())); expect(saved).not.toHaveBeenCalled();
});
it("renames a child with its parent in the path and no parent field in its payload", async () => {
  const update = vi.spyOn(expenseApi, "updateExpenseSubcategory").mockResolvedValue(categoryFixture().subcategories[0]);
  render(<ExpenseCategoryForm parentId="food" subcategory={categoryFixture().subcategories[0]} onCancel={vi.fn()} onSaved={vi.fn()} />);
  const form = within(screen.getByRole("region", { name: "Renombrar subcategoría" }));
  await userEvent.clear(form.getByLabelText("Nombre")); await userEvent.type(form.getByLabelText("Nombre"), "Agua");
  await userEvent.click(form.getByRole("button", { name: "Guardar nombre" }));
  expect(update).toHaveBeenCalledExactlyOnceWith("food", "drinks", { name: "Agua" });
});
