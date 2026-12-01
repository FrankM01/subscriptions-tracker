import { useCallback, useEffect, useState } from "react";
import { ApiError } from "../../shared/api";
import { ErrorState, LoadingState } from "../../shared/ui/Feedback";
import { formatMoney, todayInLima } from "../../shared/lib/format";
import { formatPeriod, parsePeriod } from "../../shared/lib/periods";
import { balanceApi, type BalanceSummary } from "./api";

export function MonthlyBalance() {
  const currentPeriod = todayInLima().slice(0, 7);
  const [period, setPeriod] = useState(currentPeriod);
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{ key: string; data: BalanceSummary | null; error: string }>({ key: "", data: null, error: "" });
  const parsed = parsePeriod(period);
  const valid = parsed !== null && period <= currentPeriod;
  const key = `${period}:${revision}`;
  const reload = useCallback(() => setRevision(value => value + 1), []);
  useEffect(() => {
    window.addEventListener("focus", reload);
    return () => window.removeEventListener("focus", reload);
  }, [reload]);
  useEffect(() => {
    if (!valid) return;
    let active = true;
    const selected = parsePeriod(period)!;
    balanceApi.summary(selected.year, selected.month).then(data => {
      if (active) setState({ key, data, error: "" });
    }).catch((error: unknown) => {
      if (active) setState({ key, data: null, error: error instanceof ApiError ? error.message : "No se pudo cargar el saldo del mes." });
    });
    return () => { active = false; };
  }, [period, key, valid]);
  const ready = state.key === key;
  const data = ready ? state.data : null;
  const negative = data !== null && Number(data.available_amount) < 0;
  return <section className="monthly-balance" aria-labelledby="monthly-balance-title">
    <div className="balance-heading"><div><h2 id="monthly-balance-title">Saldo disponible del mes</h2><p>{valid ? formatPeriod(period) : "Selecciona un mes"} · sin arrastre de meses anteriores</p></div>
      <label className="balance-period">Mes del saldo<input type="month" min="1900-01" max={currentPeriod} value={period} onChange={event => setPeriod(event.target.value)} /></label>
    </div>
    {!valid ? <p role="alert">Selecciona un mes desde enero de 1900 hasta el mes actual.</p> : !ready ? <LoadingState label="Calculando saldo del mes…" /> : state.error ? <ErrorState message={state.error} onRetry={reload} /> : data && <>
      <dl className="balance-equation" aria-label="Cálculo del saldo mensual">
        <div><dt>Ingresos recibidos</dt><dd>{formatMoney(data.income_amount)}</dd></div>
        <div><dt>Menos egresos realizados</dt><dd>{formatMoney(data.outflow_amount)}</dd></div>
        <div className={`balance-result${negative ? " balance-negative" : ""}`}><dt>{negative ? "Saldo negativo del mes" : "Disponible del mes"}</dt><dd>{formatMoney(data.available_amount)}</dd></div>
      </dl>
      <details className="balance-breakdown"><summary>Desglose de egresos realizados</summary><dl>
        <div><dt>Suscripciones pagadas</dt><dd>{formatMoney(data.subscriptions_amount)}</dd></div>
        <div><dt>Servicios pagados</dt><dd>{formatMoney(data.utilities_amount)}</dd></div>
        <div><dt>Gastos diarios vigentes</dt><dd>{formatMoney(data.expenses_amount)}</dd></div>
        <div><dt>Cuotas de deudas pagadas</dt><dd>{formatMoney(data.debts_amount)}</dd></div>
      </dl></details>
      {data.income_amount === "0.00" && data.outflow_amount === "0.00" && <p className="utility-help">No hay movimientos registrados en este mes.</p>}
      {negative && <p className="balance-warning">Los egresos registrados superan los ingresos recibidos de este mes.</p>}
      <p className="utility-help">Solo movimientos registrados y pagos realizados por su fecha real. No incluye pendientes ni representa tu saldo bancario. Registra cada pago una sola vez en su módulo; no lo repitas en Gastos diarios.</p>
    </>}
  </section>;
}
