import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { act, cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { incomeApi as api, IncomeAnalysis, type IncomeMonthlySummary } from "../features/income";
import { ApiError } from "../shared/api";
import { App } from "./App";

const summary: IncomeMonthlySummary = {
  year: 2025, month: 11, count: 2, total_amount: '3200.10',
  categories: [{ category_id: 'salary', category_name: 'Sueldo', count: 1, total_amount: '3000.00' }, { category_id: 'extra', category_name: 'Trabajo extra', count: 1, total_amount: '200.10' }],
  accounts: [{ account_id: 'bcp', account_name: 'BCP', count: 1, total_amount: '3000.00' }, { account_id: 'cash', account_name: 'Efectivo', count: 1, total_amount: '200.10' }],
  days: [{ received_date: '2025-11-01', count: 1, total_amount: '3000.00', cumulative_amount: '3000.00' }, { received_date: '2025-11-02', count: 0, total_amount: '0.00', cumulative_amount: '3000.00' }, { received_date: '2025-11-03', count: 1, total_amount: '200.10', cumulative_amount: '3200.10' }],
  comparison: { current_start: '2025-11-01', current_end: '2025-11-30', previous_start: '2025-10-01', previous_end: '2025-10-31', current_amount: '3200.10', previous_amount: '3000.00', difference_amount: '200.10', percentage_change: '6.67' },
};
beforeEach(() => { vi.spyOn(api, 'getMonthlySummary').mockResolvedValue(structuredClone(summary)); });
afterEach(() => { cleanup(); vi.restoreAllMocks(); window.history.replaceState({}, '', '/'); });

it('shows server totals, account/category tables, comparison intervals and zero days', async () => {
  render(<IncomeAnalysis filters={{year: 2025, month: 11}} />);
  const analysis = await screen.findByRole('region', {name: 'Análisis mensual de ingresos'});
  expect(analysis).toHaveTextContent('3,200.10'); expect(analysis).toHaveTextContent('2 ingresos');
  expect(analysis).toHaveTextContent('Los anulados están excluidos'); expect(analysis).toHaveTextContent('no es un saldo disponible');
  const comparison = screen.getByRole('region', {name: 'Comparación con el mes anterior'});
  expect(comparison).toHaveTextContent('31 de octubre de 2025'); expect(comparison).toHaveTextContent('+6.67 %');
  await userEvent.click(screen.getByText('Ver tabla: por cuenta'));
  const accounts = screen.getByRole('table', {name: 'Por cuenta: ingresos vigentes recibidos'});
  expect(within(accounts).getByRole('row', {name: /BCP/})).toHaveTextContent('3,000.00');
  await userEvent.click(screen.getByText('Ver tabla: por categoría'));
  expect(screen.getByRole('table', {name: 'Por categoría: ingresos vigentes recibidos'})).toHaveTextContent('Trabajo extra');
  await userEvent.click(screen.getByText('Ver tabla de evolución diaria y acumulada'));
  const daily = screen.getByRole('table', {name: 'Evolución de ingresos: días transcurridos del período'});
  expect(within(daily).getByRole('row', {name: /2 de noviembre/})).toHaveTextContent('0.00');
  await userEvent.click(screen.getByRole('button', {name: 'Acumulado'}));
  expect(screen.getByRole('img', {name: /Evolución acumulada/})).toBeInTheDocument();
  expect(api.getMonthlySummary).toHaveBeenCalledTimes(1);
});

it('shares URL filters between views while excluding pagination and voided state from the analysis request', async () => {
  vi.spyOn(api, 'listCategories').mockResolvedValue([{category_id: 'extra', name: 'Trabajo extra', is_active: false}]);
  vi.spyOn(api, 'listAccounts').mockResolvedValue([{account_id: 'bcp', name: 'BCP'}]);
  vi.spyOn(api, 'listIncomes').mockResolvedValue({items: [], total_count: 0, limit: 50, offset: 50});
  window.history.replaceState({}, '', '/ingresos?period=2025-11&category_id=extra&account_id=bcp&search=cliente&state=voided&page=2');
  render(<App />); await screen.findByRole('heading', {name: 'Movimientos'});
  await userEvent.click(screen.getByRole('button', {name: 'Análisis'}));
  await screen.findByRole('region', {name: 'Análisis mensual de ingresos'});
  expect(api.getMonthlySummary).toHaveBeenLastCalledWith({year: 2025, month: 11, category_id: 'extra', account_id: 'bcp', search: 'cliente'});
  expect(screen.queryByLabelText('Estado de ingresos')).toBeNull();
  expect(screen.getByLabelText('Filtrar cuenta')).toHaveValue('bcp');
  const listCalls = vi.mocked(api.listIncomes).mock.calls.length;
  await userEvent.click(screen.getByRole('button', {name: 'Limpiar filtros'}));
  await waitFor(() => expect(api.getMonthlySummary).toHaveBeenLastCalledWith({year: 2025, month: 11, category_id: undefined, account_id: undefined, search: ''}));
  expect(window.location.search).toContain('view=analysis'); expect(api.listIncomes).toHaveBeenCalledTimes(listCalls);
  await userEvent.click(screen.getByRole('button', {name: 'Movimientos'}));
  await screen.findByLabelText('Estado de ingresos');
  expect(screen.getByLabelText('Estado de ingresos')).toHaveValue('active');
});

it('opens the analysis deep link without requesting movement pages', async () => {
  vi.spyOn(api, 'listCategories').mockResolvedValue([]); vi.spyOn(api, 'listAccounts').mockResolvedValue([]);
  const movements = vi.spyOn(api, 'listIncomes');
  window.history.replaceState({}, '', '/ingresos?period=2025-11&view=analysis');render(<App />);
  await screen.findByRole('region', {name: 'Análisis mensual de ingresos'});
  expect(movements).not.toHaveBeenCalled();
});

it('keeps valid prior data for an empty current month and does not draw invented distributions', async () => {
  vi.mocked(api.getMonthlySummary).mockResolvedValue({...summary, count: 0, total_amount: '0.00', categories: [], accounts: [], days: [], comparison: {...summary.comparison, current_amount: '0.00', difference_amount: '-3000.00', percentage_change: '-100.00'}});
  render(<IncomeAnalysis filters={{year: 2025, month: 11}} />);
  await screen.findByText('No hay ingresos vigentes con estos filtros');
  const comparison = screen.getByRole('region', {name: 'Comparación con el mes anterior'});
  expect(comparison).toHaveTextContent('3,000.00'); expect(comparison).toHaveTextContent('-100.00 %');
  expect(screen.queryByRole('img')).toBeNull(); expect(screen.queryByRole('region', {name: 'Por cuenta'})).toBeNull();
});

it('explains a zero comparison baseline without displaying a fabricated percentage', async () => {
  vi.mocked(api.getMonthlySummary).mockResolvedValue({...summary, comparison: {...summary.comparison, previous_amount: '0.00', difference_amount: '3200.10', percentage_change: null}});
  render(<IncomeAnalysis filters={{year: 2025, month: 11}} />);
  expect(await screen.findByText(/Sin variación porcentual calculable/)).toBeInTheDocument();
  expect(screen.queryByText(/NaN|Infinity|100.00 %/)).toBeNull();
});

it('explains the historical lower bound with no previous period', async () => {
  vi.mocked(api.getMonthlySummary).mockResolvedValue({...summary, comparison: {...summary.comparison, current_start: '1900-01-01', current_end: '1900-01-31', previous_start: null, previous_end: null, previous_amount: null, difference_amount: null, percentage_change: null}});
  render(<IncomeAnalysis filters={{year: 1900, month: 1}} />);
  expect(await screen.findByText(/No hay período anterior disponible/)).toBeInTheDocument();
  expect(screen.queryByRole('definition', {name: 'Período anterior'})).toBeNull();
});

it('hides amounts on loading/failure and retries only the failed summary', async () => {
  let finish!: (value: IncomeMonthlySummary) => void;
  vi.mocked(api.getMonthlySummary).mockReturnValueOnce(new Promise(resolve => {finish=resolve;}));
  const {rerender} = render(<IncomeAnalysis filters={{year: 2025, month: 11}} />);
  expect(screen.getByRole('status')).toHaveTextContent('Cargando análisis de ingresos'); expect(screen.queryByText('Total recibido del período')).toBeNull();
  await act(async () => finish(summary)); await screen.findByText('Total recibido del período');
  vi.mocked(api.getMonthlySummary).mockRejectedValueOnce(new ApiError(500, 'Análisis no disponible.'));
  rerender(<IncomeAnalysis filters={{year: 2025, month: 10}} />);
  expect(await screen.findByRole('alert')).toHaveTextContent('Análisis no disponible.'); expect(screen.queryByText('Total recibido del período')).toBeNull();
  await userEvent.click(screen.getByRole('button', {name: 'Reintentar'})); await screen.findByText('Total recibido del período');
});

it('discards obsolete summary results after a month change', async () => {
  let old!: (value: IncomeMonthlySummary) => void;
  vi.mocked(api.getMonthlySummary).mockReturnValueOnce(new Promise(resolve => {old=resolve;}));
  const {rerender} = render(<IncomeAnalysis filters={{year: 2025, month: 10}} />);
  rerender(<IncomeAnalysis filters={{year: 2025, month: 11}} />);
  await screen.findByText('Total recibido del período');
  await act(async () => old({...summary, total_amount: '999.99'}));
  expect(screen.queryByText(/999.99/)).toBeNull();
});
