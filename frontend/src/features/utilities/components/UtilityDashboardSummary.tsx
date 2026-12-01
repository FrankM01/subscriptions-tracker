import { Link } from "react-router-dom";

import { formatMoney, todayInLima } from "../../../shared/lib/format";
import { useUtilitySummary } from "../hooks/queries";
import { formatPeriod } from "../../../shared/lib/periods";
import { ErrorState, LoadingState } from "../../../shared/ui/Feedback";

export function UtilityDashboardSummary() {
  const period = todayInLima().slice(0, 7);
  const { summary, loading, error, reload } = useUtilitySummary(period);

  return <section className="utility-dashboard" aria-labelledby="utility-dashboard-title">
    <div className="utility-dashboard-heading">
      <div><h2 id="utility-dashboard-title">Servicios de este mes</h2><p>{formatPeriod(period)}</p></div>
      <Link className="text-link" to={`/servicios?period=${period}`}>Ver servicios</Link>
    </div>
    {loading ? <LoadingState label="Cargando resumen de servicios…" /> : error ? (
      <ErrorState message={error} onRetry={() => reload()} />
    ) : summary && <>
      <dl className="utility-totals" aria-label="Totales de servicios del mes">
        <div><dt>Pendiente · {summary.pending_count}</dt><dd>{formatMoney(summary.total_pending)}</dd></div>
        <div><dt>Pagado · {summary.paid_count}</dt><dd>{formatMoney(summary.total_paid)}</dd></div>
      </dl>
      {summary.pending_count + summary.paid_count === 0 && <p className="utility-help">Aún no hay montos registrados para este período. Entra a Servicios para registrar tu aporte.</p>}
      <p className="utility-help">Tus aportes por período del servicio, incluidos los de servicios archivados. Un pago de este período puede haberse realizado en otro mes.</p>
    </>}
  </section>;
}
