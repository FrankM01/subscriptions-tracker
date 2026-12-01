import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MonthlyBalance } from "./MonthlyBalance";
import { balanceApi, type BalanceSummary } from "./api";
import { ApiError } from "../../shared/api";
import * as format from "../../shared/lib/format";

const totals: BalanceSummary = {
  year: 2026, month: 11, start_date: "2026-11-01", end_date: "2026-11-30", income_amount: "3000.00",
  subscriptions_amount: "100.00", utilities_amount: "150.00", expenses_amount: "200.00", debts_amount: "50.00",
  outflow_amount: "500.00", available_amount: "2500.00",
};
beforeEach(() => {
  vi.spyOn(format, "todayInLima").mockReturnValue("2026-11-30");
  vi.spyOn(balanceApi, "summary").mockResolvedValue(totals);
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

it("shows the monthly equation and actual outflow breakdown", async () => {
  render(<MonthlyBalance />);
  expect(await screen.findByText("S/ 2,500.00")).toBeInTheDocument();
  expect(balanceApi.summary).toHaveBeenCalledWith(2026,11);
  expect(screen.getByLabelText("Cálculo del saldo mensual")).toHaveTextContent("S/ 500.00");
  await userEvent.click(screen.getByText("Desglose de egresos realizados"));
  expect(screen.getByText("Suscripciones pagadas")).toBeVisible();
  expect(screen.getByText("S/ 150.00")).toBeVisible();
  expect(screen.getByText(/no lo repitas en Gastos diarios/)).toBeInTheDocument();
});
it("shows negative and empty months honestly", async () => {
  vi.mocked(balanceApi.summary).mockResolvedValueOnce({...totals, available_amount:"-500.00",income_amount:"0.00"});
  render(<MonthlyBalance />);
  expect(await screen.findByText("Saldo negativo del mes")).toBeInTheDocument();
  expect(screen.getByText(/superan los ingresos/)).toBeInTheDocument();
  vi.mocked(balanceApi.summary).mockResolvedValue({...totals, available_amount:"0.00",income_amount:"0.00",outflow_amount:"0.00"});
  fireEvent.change(screen.getByLabelText("Mes del saldo"),{target:{value:"2026-10"}});
  expect(await screen.findByText("No hay movimientos registrados en este mes.")).toBeInTheDocument();
});
it("rejects invalid/future periods without requesting them", async () => {
  render(<MonthlyBalance />); await screen.findByText("S/ 2,500.00");
  for (const value of ["", "1899-12", "2026-12"]) {
    fireEvent.change(screen.getByLabelText("Mes del saldo"),{target:{value}});
    expect(screen.getByRole("alert")).toHaveTextContent("Selecciona un mes");
  }
  expect(balanceApi.summary).toHaveBeenCalledTimes(1);
});
it("retries errors, refreshes on focus and hides stale amounts while refreshing", async () => {
  vi.mocked(balanceApi.summary).mockRejectedValueOnce(new ApiError(500,"No se pudo calcular."));
  render(<MonthlyBalance />);
  expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo calcular.");
  await userEvent.click(screen.getByRole("button",{name:"Reintentar"}));
  await screen.findByText("S/ 2,500.00");
  let finish!: (data: BalanceSummary) => void;
  vi.mocked(balanceApi.summary).mockImplementationOnce(() => new Promise(resolve => {finish=resolve;}));
  fireEvent(window,new Event("focus"));
  expect(screen.getByRole("status")).toHaveTextContent("Calculando");
  expect(screen.queryByText("S/ 2,500.00")).toBeNull();
  await act(async () => finish({...totals, available_amount:"2499.99"}));
  expect(screen.getByText("S/ 2,499.99")).toBeInTheDocument();
});
it("ignores late results from a previous month", async () => {
  let old!: (data: BalanceSummary) => void;
  vi.mocked(balanceApi.summary).mockImplementationOnce(() => new Promise(resolve => {old=resolve;}));
  render(<MonthlyBalance />);
  fireEvent.change(screen.getByLabelText("Mes del saldo"),{target:{value:"2026-10"}});
  await screen.findByText("S/ 2,500.00");
  await act(async () => old({...totals,available_amount:"9999.00"}));
  expect(screen.queryByText("S/ 9,999.00")).toBeNull();
  expect(within(screen.getByRole("region")).getByText(/octubre de 2026/)).toBeInTheDocument();
});
