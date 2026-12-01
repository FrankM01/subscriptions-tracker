import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "./App";
import { incomeApi as api, type Income, type IncomeAccount, type IncomeCategory } from "../features/income";
import { ApiError } from "../shared/api";

let categories: IncomeCategory[];
let accounts: IncomeAccount[];
let incomes: Income[];
beforeEach(() => {
  categories = [{ category_id: "salary", name: "Sueldo", is_active: true }, { category_id: "extra", name: "Trabajo extra", is_active: false }];
  accounts = [{ account_id: "cash", name: "Efectivo" }, { account_id: "bcp", name: "BCP" }];
  incomes = [{ income_id: "one", amount: "3000.00", received_date: "2025-11-13", category_id: "salary", account_id: "bcp", source: "Empresa", notes: null, is_voided: false }];
  vi.spyOn(api, "listCategories").mockImplementation(async () => structuredClone(categories));
  vi.spyOn(api, "listAccounts").mockImplementation(async () => structuredClone(accounts));
  vi.spyOn(api, "listIncomes").mockImplementation(async (filters) => {
    const period = `${filters.year}-${String(filters.month).padStart(2, "0")}`;
    const rows = incomes.filter((row) => row.received_date.startsWith(period)
      && (filters.state === "all" || row.is_voided === (filters.state === "voided"))
      && (!filters.category_id || row.category_id === filters.category_id)
      && (!filters.account_id || row.account_id === filters.account_id)
      && (!filters.search || row.source?.includes(filters.search)));
    return { items: structuredClone(rows.slice(filters.offset ?? 0, (filters.offset ?? 0) + (filters.limit ?? 50))), total_count: rows.length, limit: 50, offset: filters.offset ?? 0 };
  });
  vi.spyOn(api, "createIncome").mockImplementation(async (input) => {
    const income = { ...input, income_id: `new-${incomes.length}`, is_voided: false };
    incomes.push(income); return structuredClone(income);
  });
  vi.spyOn(api, "updateIncome").mockImplementation(async (id, input) => {
    const row = incomes.find((item) => item.income_id === id)!;
    Object.assign(row, input); return structuredClone(row);
  });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); window.history.replaceState({}, "", "/"); });

async function open(path = "/ingresos?period=2025-11") {
  window.history.replaceState({}, "", path); render(<App />);
  await screen.findByRole("heading", { name: "Movimientos" });
  await waitFor(() => expect(screen.getByRole("button", { name: "Nuevo ingreso" })).toBeEnabled());
}
async function newForm() {
  await userEvent.click(screen.getByRole("button", { name: "Nuevo ingreso" }));
  const form = screen.getByRole("region", { name: "Nuevo ingreso" });
  await userEvent.type(within(form).getByLabelText("Importe recibido (S/)"), "200,10");
  fireEvent.change(within(form).getByLabelText("Fecha de recepción"), { target: { value: "2025-10-31" } });
  await userEvent.selectOptions(within(form).getByLabelText("Categoría del ingreso"), "salary");
  await userEvent.selectOptions(within(form).getByLabelText("Cuenta de destino"), "cash");
  await userEvent.type(within(form).getByLabelText("Procedencia (opcional)"), " Cliente ");
  return form;
}

it("opens direct routes and exposes all six navigation entries", async () => {
  await open();
  expect(screen.getAllByRole("link", { name: "Ingresos" })).toHaveLength(2);
  for (const nav of screen.getAllByRole("navigation", { name: "Navegación principal" })) {
    expect(within(nav).getAllByRole("link")).toHaveLength(6);
    expect(within(nav).getByRole("link", { name: "Ingresos" })).toHaveAttribute("aria-current", "page");
  }
  expect(screen.getByText("Empresa")).toBeVisible();
  expect(screen.getByText("Sueldo · BCP")).toBeVisible();
});

it("records a historical income in its month with an explicitly chosen account", async () => {
  await open(); const form = await newForm();
  expect(within(form).queryByLabelText(/Yape|Apple Pay|Cantidad/)).toBeNull();
  await userEvent.click(within(form).getByRole("button", { name: "Guardar ingreso" }));
  await screen.findByText(/Ingreso guardado/);
  expect(api.createIncome).toHaveBeenCalledWith({ amount: "200.10", received_date: "2025-10-31", category_id: "salary", account_id: "cash", source: "Cliente", notes: null });
  expect(window.location.search).toBe("?period=2025-10");
  expect(screen.queryByRole("region", { name: "Nuevo ingreso" })).toBeNull();
  await screen.findByText("Cliente");
});

it("keeps the date and form mounted for consecutive registration while clearing the other fields", async () => {
  await open(); const form = await newForm();
  await userEvent.click(within(form).getByRole("button", { name: "Guardar y agregar otro" }));
  await waitFor(() => expect(window.location.search).toBe("?period=2025-10"));
  expect(screen.getByRole("region", { name: "Nuevo ingreso" })).toBe(form);
  expect(within(form).getByLabelText("Fecha de recepción")).toHaveValue("2025-10-31");
  expect(within(form).getByLabelText("Importe recibido (S/)")).toHaveValue("");
  expect(within(form).getByLabelText("Categoría del ingreso")).toHaveValue("");
  expect(within(form).getByLabelText("Cuenta de destino")).toHaveValue("");
  expect(within(form).getByLabelText("Procedencia (opcional)")).toHaveValue("");
});

it("retains the draft and permits retry after a server conflict", async () => {
  vi.mocked(api.createIncome).mockRejectedValueOnce(new ApiError(409, "Reactiva la categoría."));
  await open(); const form = await newForm();
  await userEvent.click(within(form).getByRole("button", { name: "Guardar ingreso" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Reactiva la categoría.");
  expect(within(form).getByLabelText("Importe recibido (S/)")).toHaveValue("200,10");
  await userEvent.click(within(form).getByRole("button", { name: "Guardar ingreso" }));
  await screen.findByText(/Ingreso guardado/);
  expect(api.createIncome).toHaveBeenCalledTimes(2);
});

it("edits an archived original category and clears optional source", async () => {
  categories[0].is_active = false;
  categories[1].is_active = true;
  await open(); await userEvent.click(screen.getByRole("button", { name: "Editar ingreso Empresa" }));
  const form = screen.getByRole("region", { name: "Editar ingreso" });
  expect(within(form).getByRole("option", { name: "Sueldo (archivada)" })).toBeInTheDocument();
  await userEvent.clear(within(form).getByLabelText("Procedencia (opcional)"));
  await userEvent.click(within(form).getByRole("button", { name: "Guardar ingreso" }));
  await screen.findByText(/Ingreso guardado/);
  expect(api.updateIncome).toHaveBeenCalledWith("one", expect.objectContaining({ category_id: "salary", source: null }));
});

it("requires confirmation to void and can restore from the voided filter", async () => {
  vi.spyOn(api, "voidIncome").mockImplementation(async (id) => { incomes[0].is_voided = true; return structuredClone(incomes[0]); });
  vi.spyOn(api, "restoreIncome").mockImplementation(async () => { incomes[0].is_voided = false; return structuredClone(incomes[0]); });
  await open(); await userEvent.click(screen.getByRole("button", { name: "Anular ingreso Empresa" }));
  expect(api.voidIncome).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Confirmar anulación" }));
  await screen.findByText(/Ingreso anulado/);
  await userEvent.selectOptions(screen.getByLabelText("Estado de ingresos"), "voided");
  await userEvent.click(await screen.findByRole("button", { name: "Restaurar ingreso Empresa" }));
  expect(screen.queryByRole("button", { name: "Editar ingreso Empresa" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Restaurar ingreso" }));
  await screen.findByText("Ingreso restaurado.");
  expect(api.restoreIncome).toHaveBeenCalledWith("one");
});

it("persists filters in the URL and resets the page when a filter changes", async () => {
  await open('/ingresos?period=2025-11&page=2');
  await waitFor(() => expect(screen.getByRole("button", { name: "Anterior" })).toBeDisabled());
  await userEvent.selectOptions(screen.getByLabelText("Filtrar cuenta"), "bcp");
  await userEvent.type(screen.getByLabelText("Buscar procedencia"), "Empresa");
  await userEvent.click(screen.getByRole("button", { name: "Buscar" }));
  expect(window.location.search).toContain('account_id=bcp'); expect(window.location.search).not.toContain('page=');
  await waitFor(() => expect(api.listIncomes).toHaveBeenLastCalledWith(expect.objectContaining({ account_id: 'bcp', search: 'Empresa', offset: 0 })));
  await userEvent.click(screen.getByRole("button", { name: "Limpiar filtros" }));
  expect(window.location.search).toBe('?period=2025-11');
});

it("recovers list and account loading failures without clearing independent data", async () => {
  vi.mocked(api.listAccounts).mockRejectedValueOnce(new ApiError(500, "No se pudieron cargar las cuentas."));
  vi.mocked(api.listIncomes).mockRejectedValueOnce(new ApiError(500, "Fallo de movimientos"));
  window.history.replaceState({}, '', '/ingresos?period=2025-11'); render(<App />);
  await screen.findByText("Fallo de movimientos");
  expect(screen.getByRole('button', { name: 'Nuevo ingreso' })).toBeDisabled();
  for (const button of screen.getAllByRole('button', { name: 'Reintentar' })) await userEvent.click(button);
  await screen.findByText('Empresa');
  await waitFor(() => expect(screen.getByRole('button', { name: 'Nuevo ingreso' })).toBeEnabled());
});

it("handles an empty catalog and preserves category drafts after duplicate errors", async () => {
  categories = [];
  vi.spyOn(api, 'createCategory').mockRejectedValueOnce(new ApiError(409, 'Nombre duplicado.')).mockImplementation(async (name) => {
    const value = { category_id: 'new', name, is_active: true }; categories.push(value); return value;
  });
  window.history.replaceState({}, '', '/ingresos/categorias'); render(<App />);
  await screen.findByText('Aún no hay categorías');
  await userEvent.click(screen.getByRole('button', { name: 'Nueva categoría' }));
  const form = screen.getByRole('region', { name: 'Nueva categoría' });
  await userEvent.type(within(form).getByLabelText('Nombre'), '  Trabajo   extra ');
  await userEvent.click(within(form).getByRole('button', { name: 'Guardar nombre' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Nombre duplicado.');
  expect(within(form).getByLabelText('Nombre')).toHaveValue('  Trabajo   extra ');
  await userEvent.click(within(form).getByRole('button', { name: 'Guardar nombre' }));
  await screen.findByRole('heading', { name: 'Trabajo extra' });
  expect(api.createCategory).toHaveBeenLastCalledWith('Trabajo extra');
});

it("renames, archives and reactivates income categories", async () => {
  vi.spyOn(api, 'updateCategory').mockImplementation(async (id, input) => {
    const item = categories.find((category) => category.category_id === id)!; Object.assign(item, input); return structuredClone(item);
  });
  window.history.replaceState({}, '', '/ingresos/categorias'); render(<App />);
  await userEvent.click(await screen.findByRole('button', { name: 'Renombrar categoría Sueldo' }));
  const input = screen.getByLabelText('Nombre'); await userEvent.clear(input); await userEvent.type(input, 'Sueldo neto');
  await userEvent.click(screen.getByRole('button', { name: 'Guardar nombre' }));
  await userEvent.click(await screen.findByRole('button', { name: 'Archivar categoría Sueldo neto' }));
  await screen.findByText('Categoría archivada. Los ingresos históricos se conservan.');
  await userEvent.click(await screen.findByRole('button', { name: 'Reactivar categoría Sueldo neto' }));
  await screen.findByText('Categoría reactivada. Los ingresos históricos se conservan.');
});

it.each(['0', '1.001', '10000000'])("rejects invalid amount %s without submitting and retains form values", async (value) => {
  await open(); const form = await newForm();
  const amount = within(form).getByLabelText('Importe recibido (S/)');
  await userEvent.clear(amount); await userEvent.type(amount, value);
  await userEvent.click(within(form).getByRole('button', { name: 'Guardar ingreso' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Ingresa un importe positivo');
  expect(api.createIncome).not.toHaveBeenCalled(); expect(amount).toHaveValue(value);
});
