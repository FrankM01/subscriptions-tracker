import { useId, useState } from "react";
import { useIncomeSummary } from "../hooks/queries";
import type { IncomeComparison, IncomeSummaryFilters } from "../types";
import { formatDate, formatMoney } from "../../../shared/lib/format";
import { EmptyState, ErrorState, LoadingState } from "../../../shared/ui/Feedback";

type Group = { id: string; name: string; count: number; total: string };
function GroupChart({ title, dimension, groups }: { title: string; dimension: string; groups: Group[] }) {
  const id = useId();
  const max = (Math.max(0, ...groups.map((group) => Number(group.total))) || 1);
  return <section className="expense-chart" aria-labelledby={id}>
    <h3 id={id}>{title}</h3>
    <ul className="expense-bars" aria-label={`Gráfico: ${title}`}>{groups.map((group) => <li key={group.id}>
      <div><span>{group.name}</span><strong>{formatMoney(group.total)}</strong></div>
      <svg viewBox="0 0 600 12" preserveAspectRatio="none" aria-hidden="true"><rect className="expense-bar-track" width="600" height="12" rx="3" /><rect className="expense-bar-fill" width={Number(group.total) / max * 600} height="12" rx="3" /></svg>
    </li>)}</ul>
    <details className="expense-chart-data"><summary>Ver tabla: {title.toLocaleLowerCase("es")}</summary><div className="expense-table-wrap"><table><caption>{title}: ingresos vigentes recibidos</caption><thead><tr><th scope="col">{dimension}</th><th scope="col">Ingresos</th><th scope="col">Total</th></tr></thead><tbody>{groups.map((group) => <tr key={group.id}><th scope="row">{group.name}</th><td>{group.count}</td><td>{formatMoney(group.total)}</td></tr>)}</tbody></table></div></details>
  </section>;
}

function Comparison({ comparison }: { comparison: IncomeComparison }) {
  const id = useId();
  const previous = comparison.previous_start !== null && comparison.previous_end !== null;
  return <section className="expense-chart" aria-labelledby={id}>
    <h3 id={id}>Comparación con el mes anterior</h3>
    <p className="utility-help">Período seleccionado: {formatDate(comparison.current_start)} al {formatDate(comparison.current_end)}.</p>
    {previous ? <>
      <p className="utility-help">Período anterior: {formatDate(comparison.previous_start!)} al {formatDate(comparison.previous_end!)}. El mes actual se compara hasta el mismo día del mes anterior, limitado a su último día; los meses cerrados se comparan completos.</p>
      <dl className="utility-totals" aria-label="Comparación de ingresos"><div><dt>Este período</dt><dd>{formatMoney(comparison.current_amount)}</dd></div><div><dt>Período anterior</dt><dd>{formatMoney(comparison.previous_amount!)}</dd></div><div><dt>Diferencia</dt><dd>{formatMoney(comparison.difference_amount!)}</dd></div></dl>
      <p className="utility-help">{comparison.percentage_change === null ? "Sin variación porcentual calculable: el período anterior no tiene ingresos vigentes." : `Variación: ${new Intl.NumberFormat("es-PE", { minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "exceptZero" }).format(Number(comparison.percentage_change))} %. Respecto al período anterior.`}</p>
    </> : <p className="utility-help">No hay período anterior disponible: el historial comienza en enero de 1900.</p>}
    <p className="utility-help">Se aplican los mismos filtros a ambos períodos y se excluyen los ingresos anulados.</p>
  </section>;
}

export function IncomeAnalysis({ filters }: { filters: IncomeSummaryFilters }) {
  const { summary, loading, error, reload } = useIncomeSummary(filters);
  const [cumulative, setCumulative] = useState(false);
  const id = useId();
  if (loading) return <LoadingState label="Cargando análisis de ingresos…" />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!summary) return null;
  const values = summary.days.map((day) => Number(cumulative ? day.cumulative_amount : day.total_amount));
  const max = (Math.max(0, ...values) || 1);
  const x = (index: number) => 45 + index / Math.max(1, values.length - 1) * 630;
  const y = (value: number) => 195 - value / max * 165;
  return <section className="expense-analysis" aria-label="Análisis mensual de ingresos">
    <div className="expense-analysis-total"><div><h2>Total recibido del período</h2><p>Dinero recibido que coincide con los filtros. Los anulados están excluidos; no es un saldo disponible.</p></div><div><strong>{formatMoney(summary.total_amount)}</strong><span>{summary.count} {summary.count === 1 ? "ingreso" : "ingresos"}</span></div></div>
    <Comparison comparison={summary.comparison} />
    {summary.count === 0 ? <EmptyState title="No hay ingresos vigentes con estos filtros" message="Selecciona otro mes, ajusta los filtros o registra un ingreso desde Movimientos. La comparación conserva los datos del período anterior." /> : <>
      <GroupChart title="Por categoría" dimension="Categoría" groups={summary.categories.map((group) => ({ id: group.category_id, name: group.category_name, count: group.count, total: group.total_amount }))} />
      <GroupChart title="Por cuenta" dimension="Cuenta" groups={summary.accounts.map((group) => ({ id: group.account_id, name: group.account_name, count: group.count, total: group.total_amount }))} />
      <section className="expense-chart" aria-labelledby={id}>
        <div className="expense-chart-heading"><h3 id={id}>Evolución de ingresos</h3><div className="expense-mode" role="group" aria-label="Tipo de evolución de ingresos"><button className="button button-quiet" type="button" aria-pressed={!cumulative} onClick={() => setCumulative(false)}>Diario</button><button className="button button-quiet" type="button" aria-pressed={cumulative} onClick={() => setCumulative(true)}>Acumulado</button></div></div>
        <p className="utility-help">{cumulative ? "Suma recibida desde el primer día del mes. Los días sin ingresos mantienen el acumulado." : "Importe recibido cada día. Los días transcurridos sin ingresos muestran cero."} No se incluyen días futuros.</p>
        <p className="expense-chart-scale">Escala máxima: {formatMoney(max)}</p>
        <svg className="expense-timeline" viewBox="0 0 720 210" role="img" aria-label={`Evolución ${cumulative ? "acumulada" : "diaria"} de ingresos en soles; datos completos en la tabla siguiente`}>
          <line x1="45" x2="675" y1="195" y2="195" className="expense-axis" /><line x1="45" x2="675" y1="30" y2="30" className="expense-axis" />
          <polyline points={values.map((value, index) => `${x(index)},${y(value)}`).join(" ")} className="expense-line" />
          {values.map((value, index) => <circle key={summary.days[index].received_date} cx={x(index)} cy={y(value)} r="3" className="expense-point"><title>{formatDate(summary.days[index].received_date)}: {formatMoney(cumulative ? summary.days[index].cumulative_amount : summary.days[index].total_amount)}</title></circle>)}
        </svg>
        <div className="expense-chart-days" aria-hidden="true"><span>Día 1</span><span>Día {summary.days.length}</span></div>
        <details className="expense-chart-data"><summary>Ver tabla de evolución diaria y acumulada</summary><div className="expense-table-wrap"><table><caption>Evolución de ingresos: días transcurridos del período</caption><thead><tr><th scope="col">Fecha</th><th scope="col">Ingresos</th><th scope="col">Diario</th><th scope="col">Acumulado</th></tr></thead><tbody>{summary.days.map((day) => <tr key={day.received_date}><th scope="row">{formatDate(day.received_date)}</th><td>{day.count}</td><td>{formatMoney(day.total_amount)}</td><td>{formatMoney(day.cumulative_amount)}</td></tr>)}</tbody></table></div></details>
      </section>
    </>}
  </section>;
}
