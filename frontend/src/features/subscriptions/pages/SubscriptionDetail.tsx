import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useSubscriptionDetail } from "../hooks/queries";
import { useSubscriptionActions } from "../hooks/actions";
import { ConfirmDialog } from "../../../shared/ui/Modal";
import { RenewalConfirmationModal } from "../components/RenewalConfirmationModal";
import { SubscriptionFormModal } from "../components/SubscriptionForm";
import { EmptyState, ErrorState, LoadingState } from "../../../shared/ui/Feedback";
import { Icon } from "../../../shared/ui/Icon";
import { formatDate, formatMoney } from "../../../shared/lib/format";

export function SubscriptionDetail() {
  const { subscriptionId = "" } = useParams();
  const navigate = useNavigate();
  const { subscription, renewals, loading, error, reload: load } = useSubscriptionDetail(subscriptionId);
  const actions = useSubscriptionActions(subscriptionId);
  const { busy, error: actionError, setError: setActionError } = actions;
  const [modal, setModal] = useState<"confirm" | "edit" | "undo" | "delete" | null>(null);
  useEffect(() => { setModal(null); }, [subscriptionId]);

  function refreshAndClose() { setModal(null); setActionError(""); load(); }
  async function undoLatest() {
    const result = await actions.undoRenewal(subscriptionId);
    if (result.ok) { setModal(null); load(); }
    else if (!result.stale) setModal(null);
  }
  async function deletePermanently() {
    const result = await actions.deleteSubscription(subscriptionId);
    if (result.ok) navigate("/suscripciones", { replace: true });
    else if (!result.stale) setModal(null);
  }
  async function toggleActive() {
    if (!subscription) return;
    if (!subscription.is_active) { setModal("edit"); return; }
    const result = await actions.updateSubscription(subscriptionId, { is_active: false }, "No se pudo actualizar el estado.");
    if (result.ok) load();
  }

  if (loading) return <LoadingState label="Cargando detalle…" />;
  if (error || !subscription) return <><Link className="back-link" to="/suscripciones">← Volver a suscripciones</Link><ErrorState message={error || "No encontramos esta suscripción."} onRetry={() => void load()} /></>;

  return (
    <>
      <Link className="back-link" to="/suscripciones">← Todas las suscripciones</Link>
      <div className="detail-heading">
        <div className="detail-title-group"><span className="service-avatar avatar-large">{subscription.name.trim().charAt(0).toUpperCase() || "S"}</span><div><div className="eyebrow">DETALLE DE SUSCRIPCIÓN</div><h1>{subscription.name}</h1><span className={`status-badge ${subscription.is_active ? "badge-active" : "badge-inactive"}`}><span />{subscription.is_active ? "Activa" : "Inactiva"}</span></div></div>
        <div className="detail-actions">
          <button className="button button-quiet" onClick={() => setModal("edit")} type="button">Editar</button>
          <button className="button button-quiet" disabled={busy} onClick={() => void toggleActive()} type="button">{busy ? "Guardando…" : subscription.is_active ? "Archivar" : "Reactivar"}</button>
          {renewals.length === 0 && <button className="button button-danger-quiet" onClick={() => setModal("delete")} type="button">Eliminar</button>}
        </div>
      </div>
      {actionError && <div className="inline-error" role="alert">{actionError}<button aria-label="Cerrar mensaje" onClick={() => setActionError("")} type="button"><Icon name="close" /></button></div>}

      <section className="detail-overview">
        <div className="detail-metric"><span>Precio</span><strong>{formatMoney(subscription.cost)}</strong><small>por {subscription.billing_cycle === "monthly" ? "mes" : "año"}</small></div>
        <div className="detail-metric"><span>Frecuencia</span><strong>{subscription.billing_cycle === "monthly" ? "Mensual" : "Anual"}</strong><small>cobro recurrente</small></div>
        <div className="detail-metric renewal-metric"><span>Próxima fecha pendiente</span><strong><Icon name="calendar" />{formatDate(subscription.renewal_date)}</strong><small>El cobro no se registra automáticamente</small></div>
        {subscription.is_active && <button className="button button-primary detail-confirm" onClick={() => setModal("confirm")} type="button"><Icon name="check" />Confirmar cobro</button>}
      </section>

      {renewals.length > 0 && <p className="utility-help">Esta suscripción tiene pagos registrados y no se puede eliminar. Puedes archivarla para conservar su historial y el saldo mensual.</p>}
      <section className="history-panel">
        <div className="panel-heading"><div><div className="eyebrow">REGISTRO DE PAGOS</div><h2>Historial</h2></div><span className="count-pill">{renewals.length} {renewals.length === 1 ? "pago" : "pagos"}</span></div>
        {renewals.length === 0 ? <EmptyState title="Aún no hay pagos registrados" message="Cuando confirmes una renovación, aparecerá aquí con su fecha e importe pagados." /> : (
          <div className="history-list">{renewals.map((renewal, index) => <article className="history-row" key={renewal.renewal_id}>
            <span className="history-check"><Icon name="check" /></span>
            <div className="history-description"><strong>{formatDate(renewal.scheduled_date)}</strong><small>Período previsto · pagado el {formatDate(renewal.paid_date)}</small></div>
            <strong className="history-amount">{formatMoney(renewal.paid_amount)}</strong>
            {index === 0 && <button className="button button-quiet button-small undo-button" onClick={() => setModal("undo")} type="button">Deshacer último</button>}
          </article>)}</div>
        )}
      </section>
      {modal === "edit" && <SubscriptionFormModal subscription={subscription} onClose={() => setModal(null)} onSaved={() => void refreshAndClose()} />}
      {modal === "confirm" && <RenewalConfirmationModal subscription={subscription} onClose={() => setModal(null)} onSaved={() => void refreshAndClose()} />}
      {modal === "undo" && <ConfirmDialog
        title="Deshacer último cobro"
        message="Se quitará el último pago del historial y se restaurará su fecha pendiente anterior."
        confirmLabel="Deshacer cobro"
        busy={busy}
        onCancel={() => setModal(null)}
        onConfirm={() => void undoLatest()}
      />}
      {modal === "delete" && <ConfirmDialog
        title="Eliminar suscripción"
        message={`Se eliminará ${subscription.name} solo si no tiene pagos registrados. Si tiene historial, cancela y usa Archivar para conservarlo. Esta acción no se puede deshacer.`}
        confirmLabel="Eliminar definitivamente"
        destructive
        busy={busy}
        onCancel={() => setModal(null)}
        onConfirm={() => void deletePermanently()}
      />}
    </>
  );
}
