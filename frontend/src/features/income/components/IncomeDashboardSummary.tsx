import { Link } from "react-router-dom";
import { useIncomeSummary } from "../hooks/queries";
import { formatMoney, todayInLima } from "../../../shared/lib/format";
import { formatPeriod, parsePeriod } from "../../../shared/lib/periods";
import { ErrorState, LoadingState } from "../../../shared/ui/Feedback";

export function IncomeDashboardSummary() {
  const period = todayInLima().slice(0, 7);
  const { summary, loading, error, reload } = useIncomeSummary(parsePeriod(period)!);
  return <section className="utility-dashboard" aria-labelledby="income-dashboard-title">
    <div className="utility-dashboard-heading"><div><h2 id="income-dashboard-title">Ingresos recibidos de este mes</h2><p>{formatPeriod(period)}</p></div><Link className="text-link" to={`/ingresos?period=${period}&view=analysis`}>Ver análisis de ingresos</Link></div>
    {loading ? <LoadingState label="Cargando resumen de ingresos…" /> : error ? <ErrorState message={error} onRetry={reload} /> : summary && <>
      <dl className="utility-totals" aria-label="Totales de ingresos del mes"><div><dt>Ingresos vigentes · {summary.count}</dt><dd>{formatMoney(summary.total_amount)}</dd></div></dl>
      {summary.count === 0 && <p className="utility-help">Aún no hay ingresos vigentes registrados este mes.</p>}
      <p className="utility-help">Por fecha real de recepción, sin anulados. Es dinero recibido, no un saldo disponible ni una resta de los pagos y gastos de otros módulos.</p>
    </>}
  </section>;
}
