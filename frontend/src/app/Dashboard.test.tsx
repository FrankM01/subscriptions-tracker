import { balanceApi } from "../features/balance";
import { incomeApi } from "../features/income";
import { utilityApi } from "../features/utilities";
import { subscriptionApi } from "../features/subscriptions";
import { debtApi } from "../features/debts";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { expenseApi as api } from "../features/expenses";
import { ApiError } from "../shared/api";
import * as format from "../shared/lib/format";
import type { UtilityMonthlySummary } from "../features/utilities";
import { Dashboard } from "./Dashboard";

const totals: UtilityMonthlySummary = {
  year: 2026, month: 11, pending_count: 2, paid_count: 1,
  total_pending: "45.10", total_paid: "20.20",
};

const incomeTotals: Awaited<ReturnType<typeof incomeApi.getMonthlySummary>> = {
  year: 2026, month: 11, count: 2, total_amount: "3200.10", categories: [], accounts: [], days: [],
  comparison: { current_start: "2026-11-01", current_end: "2026-11-30", previous_start: "2026-10-01", previous_end: "2026-10-30", current_amount: "3200.10", previous_amount: "3000.00", difference_amount: "200.10", percentage_change: "6.67" },
};

beforeEach(() => {
  vi.spyOn(balanceApi, "summary").mockResolvedValue({year:2026,month:11,start_date:"2026-11-01",end_date:"2026-11-30",income_amount:"3200.10",subscriptions_amount:"0.00",utilities_amount:"0.00",expenses_amount:"14.00",debts_amount:"0.00",outflow_amount:"14.00",available_amount:"3186.10"});
  vi.spyOn(incomeApi, "getMonthlySummary").mockResolvedValue(incomeTotals);
  vi.spyOn(format, "todayInLima").mockReturnValue("2026-11-30");
  vi.spyOn(api, "getExpenseMonthlySummary").mockResolvedValue({ year: 2026, month: 11, count: 2, total_amount: "14.00", categories: [], subcategories: [], days: [] });
  vi.spyOn(subscriptionApi, "getSummary").mockResolvedValue({ total_monthly_cost: "100.00" });
  vi.spyOn(subscriptionApi, "getAlerts").mockResolvedValue([]);
  vi.spyOn(subscriptionApi, "listSubscriptions").mockResolvedValue([]);
  vi.spyOn(utilityApi, "getUtilityMonthlySummary").mockResolvedValue(totals);
  vi.spyOn(debtApi, "getDebtMonthlySummary").mockResolvedValue({
    year: 2026, month: 11, pending_count: 2, paid_count: 1,
    total_pending: "200.50", total_paid: "100.25",
    overdue_before_month_count: 1, total_overdue_before_month: "75.00",
  });
});

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

function openDashboard() { render(<MemoryRouter><Dashboard /></MemoryRouter>); }

it("separates subscription estimates from service totals and links to the Lima period", async () => {
  openDashboard();
  const services = await screen.findByRole("region", { name: "Servicios de este mes" });
  await within(services).findByText("Pendiente · 2");
  expect(utilityApi.getUtilityMonthlySummary).toHaveBeenCalledWith(2026, 11);
  expect(within(services).getByText("Pagado · 1")).toBeInTheDocument();
  expect(services).toHaveTextContent("45.10");
  expect(services).toHaveTextContent("20.20");
  expect(services).toHaveTextContent("noviembre de 2026");
  expect(within(services).getByRole("link", { name: "Ver servicios" })).toHaveAttribute("href", "/servicios?period=2026-11");
  expect(screen.getByRole("region", { name: "Gasto mensual estimado" })).toHaveTextContent("100.00");
  expect(screen.getByText(/El monto mensual de suscripciones es una estimación/)).toBeInTheDocument();
  expect(services).toHaveTextContent("Un pago de este período puede haberse realizado en otro mes.");
});

it("shows an unrecorded month honestly while retaining a path to Services", async () => {
  vi.mocked(utilityApi.getUtilityMonthlySummary).mockResolvedValue({ ...totals, pending_count: 0, paid_count: 0, total_pending: "0.00", total_paid: "0.00" });
  openDashboard();
  expect(await screen.findByText(/Aún no hay montos registrados para este período/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Ver servicios" })).toBeInTheDocument();
});

it("retries Services independently when subscriptions loaded successfully", async () => {
  vi.mocked(utilityApi.getUtilityMonthlySummary).mockRejectedValueOnce(new ApiError(500, "No se pudo consultar Servicios."));
  openDashboard();
  const services = screen.getByRole("region", { name: "Servicios de este mes" });
  expect(await within(services).findByRole("alert")).toHaveTextContent("No se pudo consultar Servicios.");
  expect(screen.getByRole("region", { name: "Gasto mensual estimado" })).toHaveTextContent("100.00");
  expect(within(services).queryByLabelText("Totales de servicios del mes")).not.toBeInTheDocument();
  await userEvent.click(within(services).getByRole("button", { name: "Reintentar" }));
  await within(services).findByText("Pendiente · 2");
  expect(utilityApi.getUtilityMonthlySummary).toHaveBeenCalledTimes(2);
  expect(subscriptionApi.getSummary).toHaveBeenCalledTimes(1);
});

it("keeps Services available when the subscription section fails", async () => {
  vi.mocked(subscriptionApi.getSummary).mockRejectedValue(new ApiError(500, "No se pudo consultar Suscripciones."));
  openDashboard();
  expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo consultar Suscripciones.");
  const services = screen.getByRole("region", { name: "Servicios de este mes" });
  expect(await within(services).findByText("Pendiente · 2")).toBeInTheDocument();
  expect(within(services).getByRole("link", { name: "Ver servicios" })).toBeInTheDocument();
});

it("does not show zero totals while the service summary is still loading", async () => {
  let resolve: (value: UtilityMonthlySummary) => void = () => {};
  vi.mocked(utilityApi.getUtilityMonthlySummary).mockReturnValue(new Promise((done) => { resolve = done; }));
  openDashboard();
  const services = screen.getByRole("region", { name: "Servicios de este mes" });
  expect(within(services).getByRole("status")).toHaveTextContent("Cargando resumen de servicios");
  expect(within(services).queryByText("Pendiente · 0")).not.toBeInTheDocument();
  resolve(totals);
  await waitFor(() => expect(within(services).queryByRole("status")).not.toBeInTheDocument());
  expect(within(services).getByText("Pendiente · 2")).toBeInTheDocument();
});

it("separates monthly debt installments from earlier arrears and subscription estimates", async () => {
  openDashboard();
  const debts = screen.getByRole("region", { name: "Deudas de este mes" });
  await within(debts).findByText("Cuotas pendientes · 2");
  expect(debtApi.getDebtMonthlySummary).toHaveBeenCalledWith(2026, 11);
  expect(debts).toHaveTextContent("200.50");
  expect(debts).toHaveTextContent("100.25");
  expect(debts).toHaveTextContent("1 cuota vencida pendiente");
  expect(debts).toHaveTextContent("75.00");
  expect(within(debts).getByRole("link", { name: "Ver cuotas del mes" })).toHaveAttribute("href", "/deudas?period=2026-11");
  expect(within(debts).getByRole("link", { name: "Ver todas las deudas" })).toHaveAttribute("href", "/deudas");
  expect(screen.getByRole("region", { name: "Gasto mensual estimado" })).toHaveTextContent("100.00");
  expect(debts).toHaveTextContent("incluidas deudas archivadas");
});

it("retains earlier arrears even when no installments fall in the current month", async () => {
  vi.mocked(debtApi.getDebtMonthlySummary).mockResolvedValue({
    year: 2026, month: 11, pending_count: 0, paid_count: 0,
    total_pending: "0.00", total_paid: "0.00",
    overdue_before_month_count: 2, total_overdue_before_month: "150.00",
  });
  openDashboard();
  const debts = screen.getByRole("region", { name: "Deudas de este mes" });
  expect(await within(debts).findByText("No hay cuotas con vencimiento este mes.")).toBeInTheDocument();
  expect(debts).toHaveTextContent("2 cuotas vencidas pendientes");
  expect(debts).toHaveTextContent("150.00");
});

it("retries debt failures independently without showing stale or zero amounts", async () => {
  vi.mocked(debtApi.getDebtMonthlySummary).mockRejectedValueOnce(new ApiError(500, "No se pudo consultar Deudas."));
  openDashboard();
  const debts = screen.getByRole("region", { name: "Deudas de este mes" });
  expect(await within(debts).findByRole("alert")).toHaveTextContent("No se pudo consultar Deudas.");
  expect(within(debts).queryByLabelText("Totales de deudas del mes")).not.toBeInTheDocument();
  expect(screen.getByRole("region", { name: "Gasto mensual estimado" })).toHaveTextContent("100.00");
  await userEvent.click(within(debts).getByRole("button", { name: "Reintentar" }));
  await within(debts).findByText("Cuotas pendientes · 2");
  expect(debtApi.getDebtMonthlySummary).toHaveBeenCalledTimes(2);
  expect(subscriptionApi.getSummary).toHaveBeenCalledTimes(1);
  expect(utilityApi.getUtilityMonthlySummary).toHaveBeenCalledTimes(1);
});

it("does not invent zero debt totals while loading and explains a fully empty result", async () => {
  let finish: (value: Awaited<ReturnType<typeof debtApi.getDebtMonthlySummary>>) => void = () => {};
  vi.mocked(debtApi.getDebtMonthlySummary).mockReturnValue(new Promise((resolve) => { finish = resolve; }));
  openDashboard();
  const debts = screen.getByRole("region", { name: "Deudas de este mes" });
  expect(within(debts).getByRole("status")).toHaveTextContent("Cargando resumen de deudas");
  expect(within(debts).queryByLabelText("Totales de deudas del mes")).not.toBeInTheDocument();
  finish({ year: 2026, month: 11, pending_count: 0, paid_count: 0, total_pending: "0.00",
    total_paid: "0.00", overdue_before_month_count: 0, total_overdue_before_month: "0.00" });
  expect(await within(debts).findByText("No hay cuotas con vencimiento este mes.")).toBeInTheDocument();
  expect(within(debts).getByText("No tienes cuotas pendientes vencidas de meses anteriores.")).toBeInTheDocument();
});

it("separates performed daily expenses and retries their summary independently", async () => {
  vi.mocked(api.getExpenseMonthlySummary).mockRejectedValueOnce(new ApiError(500, "No se pudo consultar gastos."));
  openDashboard();
  const expenses = screen.getByRole("region", { name: "Gastos diarios de este mes" });
  expect(await within(expenses).findByRole("alert")).toHaveTextContent("No se pudo consultar gastos.");
  expect(within(expenses).queryByLabelText("Totales de gastos diarios del mes")).not.toBeInTheDocument();
  await userEvent.click(within(expenses).getByRole("button", { name: "Reintentar" }));
  expect(await within(expenses).findByText("Gastos vigentes · 2")).toBeInTheDocument();
  expect(expenses).toHaveTextContent("14.00");
  expect(expenses).toHaveTextContent("no incorpora pagos de los otros módulos");
  expect(within(expenses).getByRole("link", { name: "Ver análisis de gastos" })).toHaveAttribute("href", "/gastos?period=2026-11&view=analysis");
  expect(api.getExpenseMonthlySummary).toHaveBeenCalledWith(expect.objectContaining({ year: 2026, month: 11 }));
  expect(subscriptionApi.getSummary).toHaveBeenCalledTimes(1);
});

it("does not invent daily expense totals while loading and explains an empty month", async () => {
  let finish: (value: Awaited<ReturnType<typeof api.getExpenseMonthlySummary>>) => void = () => {};
  vi.mocked(api.getExpenseMonthlySummary).mockReturnValueOnce(new Promise((resolve) => { finish = resolve; }));
  openDashboard();
  const expenses = screen.getByRole("region", { name: "Gastos diarios de este mes" });
  expect(within(expenses).getByRole("status")).toHaveTextContent("Cargando resumen de gastos diarios");
  expect(within(expenses).queryByLabelText("Totales de gastos diarios del mes")).not.toBeInTheDocument();
  finish({ year: 2026, month: 11, count: 0, total_amount: "0.00", categories: [], subcategories: [], days: [] });
  expect(await within(expenses).findByText("Aún no hay gastos diarios vigentes registrados este mes.")).toBeInTheDocument();
  expect(expenses).toHaveTextContent("0.00");
  expect(within(expenses).getByRole("link", { name: "Ver análisis de gastos" })).toBeInTheDocument();
});

it("keeps the subscription estimate above the other modules and alerts below them with one grouped query", async () => {
  openDashboard();
  const estimate = await screen.findByRole("region", { name: "Gasto mensual estimado" });
  const services = screen.getByRole("region", { name: "Servicios de este mes" });
  const debts = screen.getByRole("region", { name: "Deudas de este mes" });
  const expenses = screen.getByRole("region", { name: "Gastos diarios de este mes" });
  const income = screen.getByRole("region", { name: "Ingresos recibidos de este mes" });
  const alerts = screen.getByRole("heading", { name: "Cobros pendientes de suscripciones" });
  for (const [first, next] of [[estimate, services], [services, debts], [debts, expenses], [expenses, income], [income, alerts]]) {
    expect(first.compareDocumentPosition(next) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  }
  expect(subscriptionApi.getSummary).toHaveBeenCalledTimes(1);
  expect(subscriptionApi.getAlerts).toHaveBeenCalledTimes(1);
  expect(subscriptionApi.listSubscriptions).toHaveBeenCalledTimes(1);
});

it("keeps received income separate from estimated costs and real expenses", async () => {
  openDashboard();
  const income = screen.getByRole('region', { name: 'Ingresos recibidos de este mes' });
  expect(await within(income).findByText('Ingresos vigentes · 2')).toBeInTheDocument();
  expect(income).toHaveTextContent('3,200.10');
  expect(income).toHaveTextContent('no un saldo disponible');
  expect(within(income).getByRole('link', { name: 'Ver análisis de ingresos' })).toHaveAttribute('href', '/ingresos?period=2026-11&view=analysis');
  expect(incomeApi.getMonthlySummary).toHaveBeenCalledWith(expect.objectContaining({ year: 2026, month: 11 }));
  expect(screen.getByRole('region', { name: 'Gasto mensual estimado' })).toHaveTextContent('100.00');
  expect(screen.getByRole('region', { name: 'Gastos diarios de este mes' })).toHaveTextContent('14.00');
});

it("retries income alone and never turns an error into a zero total", async () => {
  vi.mocked(incomeApi.getMonthlySummary).mockRejectedValueOnce(new ApiError(500, 'Ingresos no disponibles.'));
  openDashboard();
  const income = screen.getByRole('region', { name: 'Ingresos recibidos de este mes' });
  expect(await within(income).findByRole('alert')).toHaveTextContent('Ingresos no disponibles.');
  expect(within(income).queryByLabelText('Totales de ingresos del mes')).toBeNull();
  await userEvent.click(within(income).getByRole('button', { name: 'Reintentar' }));
  await within(income).findByText('Ingresos vigentes · 2');
  expect(incomeApi.getMonthlySummary).toHaveBeenCalledTimes(2);
  expect(subscriptionApi.getSummary).toHaveBeenCalledTimes(1);
  expect(utilityApi.getUtilityMonthlySummary).toHaveBeenCalledTimes(1);
  expect(debtApi.getDebtMonthlySummary).toHaveBeenCalledTimes(1);
  expect(api.getExpenseMonthlySummary).toHaveBeenCalledTimes(1);
});

it("does not invent income amounts while loading and explains a truly empty month", async () => {
  let finish!: (value: typeof incomeTotals) => void;
  vi.mocked(incomeApi.getMonthlySummary).mockReturnValueOnce(new Promise((resolve) => { finish = resolve; }));
  openDashboard();
  const income = screen.getByRole('region', { name: 'Ingresos recibidos de este mes' });
  expect(within(income).getByRole('status')).toHaveTextContent('Cargando resumen de ingresos');
  expect(within(income).queryByLabelText('Totales de ingresos del mes')).toBeNull();
  finish({ ...incomeTotals, count: 0, total_amount: '0.00' });
  expect(await within(income).findByText('Aún no hay ingresos vigentes registrados este mes.')).toBeInTheDocument();
  expect(income).toHaveTextContent('0.00');
});
