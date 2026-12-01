import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { EmptyState, ErrorState, LoadingState } from "../../../shared/ui/Feedback";
import { UtilityForm } from "../components/UtilityForms";
import { formatDate, formatMoney } from "../../../shared/lib/format";
import { useUtilityMonth, useUtilityPeriod } from "../hooks/queries";
import { parsePeriod } from "../../../shared/lib/periods";

export function Utilities() {
  const [params, setParams] = useSearchParams();
  const period = useUtilityPeriod(params.get("period"));
  const { utilities, rows, filter, setFilter, summary, loading, error, reload } = useUtilityMonth(period);
  const [creating, setCreating] = useState(false);

  return <>
    <div className="page-heading">
      <div><h1>Servicios</h1><p>Luz, agua, internet y otros servicios de tu hogar. Aquí llevas el control de tu aporte personal.</p></div>
      <button className="button button-primary" type="button" disabled={creating} onClick={() => setCreating(true)}>Nuevo servicio</button>
    </div>
    {creating && <UtilityForm onCancel={() => setCreating(false)} onSaved={() => { setCreating(false); reload(); }} />}
    <div className="utility-controls">
      <label className="field"><span>Mes de servicios</span><input type="month" required min="1900-01" max="9999-12" value={period} disabled={creating} onChange={(event) => { if (parsePeriod(event.target.value)) setParams({ period: event.target.value }); }} /></label>
      <label className="field"><span>Mostrar registros</span><select value={filter} onChange={(event) => setFilter(event.target.value as typeof filter)}>
        <option value="all">Todos</option><option value="pending">Pendientes</option><option value="paid">Pagados</option><option value="missing">Sin registro este mes</option>
      </select></label>
    </div>
    {loading ? <LoadingState label="Cargando servicios…" /> : error ? <ErrorState message={error} onRetry={() => reload()} /> : <>
      {summary && <dl className="utility-totals" aria-label="Resumen del período">
        <div><dt>Pendiente · {summary.pending_count}</dt><dd>{formatMoney(summary.total_pending)}</dd></div>
        <div><dt>Pagado · {summary.paid_count}</dt><dd>{formatMoney(summary.total_paid)}</dd></div>
      </dl>}
      <p className="utility-help">Importes por período del servicio. Incluyen los registros de servicios archivados; un mes sin registro no genera deuda.</p>
      {utilities.length === 0 ? <EmptyState title="Aún no tienes servicios registrados" message="Agrega tu primer servicio y registra el monto que te corresponde pagar." action={{ label: "Crear servicio", onClick: () => setCreating(true) }} /> :
        <section className="list-panel" aria-label="Catálogo de servicios">
          <div className="list-toolbar utility-catalog-toolbar"><h2>Mis servicios</h2><span className="results-count">{rows.length} {rows.length === 1 ? "servicio" : "servicios"}</span></div>
          {rows.length === 0 ? <EmptyState title="No hay registros con este filtro" message="Prueba otro estado o selecciona otro mes." /> : <ul className="utility-catalog">
            {rows.map(({ utility, current, lastPayment }) => <li className="utility-month-row" key={utility.utility_id}>
              <div className="utility-row-copy"><Link to={`/servicios/${utility.utility_id}?period=${period}`}><strong>{utility.name}</strong></Link>
                {utility.provider && <small>{utility.provider}</small>}
                <small>{utility.is_active ? "Activo" : "Archivado"}</small>
              </div>
              <div className="utility-row-copy utility-row-amount"><strong>{current ? formatMoney(current.amount) : "Sin registro"}</strong>
                <small>{current ? current.status === "paid" ? `Pagado el ${formatDate(current.paid_date!)}` : current.due_date ? `Vence el ${formatDate(current.due_date)}` : "Pendiente · sin vencimiento" : lastPayment ? `Último pago: ${formatMoney(lastPayment.amount)}` : "Aún no hay pagos anteriores"}</small>
              </div>
              <span className={`status-badge ${current?.status === "paid" ? "badge-active" : "badge-inactive"}`}>{current ? current.status === "paid" ? "Pagado" : "Pendiente" : "Sin registro"}</span>
              <Link className="button button-quiet button-small" aria-label={`Ver ${utility.name}`} to={`/servicios/${utility.utility_id}?period=${period}`}>Ver detalle</Link>
            </li>)}
          </ul>}
        </section>}
    </>}
  </>;
}
