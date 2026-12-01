import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { IncomeAnalysis } from "../components/IncomeAnalysis";
import { IncomeForm } from "../components/IncomeForms";
import { useIncomeAccounts, useIncomeCategories, useIncomeMovements } from "../hooks/queries";
import { PAGE_SIZE, useIncomeFilters } from "../hooks/filters";
import { useIncomeActions } from "../hooks/actions";
import { EmptyState, ErrorState, LoadingState } from "../../../shared/ui/Feedback";
import { Icon } from "../../../shared/ui/Icon";
import { formatDate, formatMoney, todayInLima } from "../../../shared/lib/format";
import { formatPeriod, parsePeriod } from "../../../shared/lib/periods";
import type { Income } from "../types";

type Editor = { kind: "new" } | { kind: "edit" | "void" | "restore"; income: Income };

export function Incomes() {
  const filters = useIncomeFilters();
  const { scope, period, analysis, categoryId, accountId, search, state, page, setParams, setPage } = filters;
  const catalog = useIncomeCategories();
  const accounts = useIncomeAccounts();
  const movements = useIncomeMovements(filters.listFilters, !analysis);
  const { result, loading, error, reload } = movements;
  const { busy, error: actionError, setError: setActionError, voidIncome, restoreIncome } = useIncomeActions(scope);
  const [notice, setNotice] = useState("");
  const noticeRef = useRef<HTMLParagraphElement>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const [editorState, setEditorState] = useState<{ scope: string; nextScope?: string; editor: Editor } | null>(null);
  const editor = editorState && (editorState.scope === scope || editorState.nextScope === scope) ? editorState.editor : null;
  useEffect(() => {
    setEditorState((current) => !current || current.scope === scope ? current
      : current.nextScope === scope ? { scope, editor: current.editor } : null);
  }, [scope]);
  const [searchDraft, setSearchDraft] = useState(search);
  useEffect(() => { setSearchDraft(search); }, [search]);
  useEffect(() => {
    if (result && result.total_count > 0 && result.items.length === 0 && page > 1) {
      setPage(Math.ceil(result.total_count / PAGE_SIZE), true);
    }
  }, [result, page, setPage]);
  function openEditor(value: Editor, trigger?: HTMLButtonElement) {
    triggerRef.current = trigger ?? null;
    setEditorState({ scope, editor: value }); setNotice(""); setActionError("");
  }
  function cancel() {
    setEditorState(null); setActionError("");
    requestAnimationFrame(() => triggerRef.current?.focus());
  }
  function saved(income: Income, another: boolean) {
    const nextPeriod = income.received_date.slice(0, 7);
    setNotice(`Ingreso guardado. Mostrando ${formatPeriod(nextPeriod)}.`);
    setEditorState((current) => another && current ? { ...current, nextScope: new URLSearchParams({ period: nextPeriod }).toString() } : null);
    setParams({ period: nextPeriod }); reload();
    if (!another) requestAnimationFrame(() => noticeRef.current?.focus());
  }
  async function changeState(income: Income, restore: boolean) {
    const response = restore ? await restoreIncome(income.income_id) : await voidIncome(income.income_id);
    if (response.ok) {
      setEditorState(null); reload();
      setNotice(restore ? "Ingreso restaurado." : "Ingreso anulado. Puedes recuperarlo desde el filtro Anulados.");
      requestAnimationFrame(() => noticeRef.current?.focus());
    }
  }
  function changeFilters(fields: Record<string, string>) { setNotice(""); filters.changeFilters(fields); }
  const catalogReady = !catalog.loading && !catalog.error && !accounts.loading && !accounts.error;
  const available = catalogReady && catalog.categories.some((item) => item.is_active) && accounts.accounts.length > 0;
  const disabled = !!editor || busy;
  const groups = new Map<string, Income[]>();
  result?.items.forEach((income) => groups.set(income.received_date, [...(groups.get(income.received_date) ?? []), income]));
  return <>
    <div className="page-heading">
      <div><h1>Ingresos</h1><p>Registra el dinero que recibes y consulta su procedencia.</p></div>
      <div className="detail-actions"><Link className="button button-quiet" to="/ingresos/categorias">Administrar categorías</Link><button className="button button-primary" type="button" disabled={disabled || !available} onClick={(event) => openEditor({ kind: "new" }, event.currentTarget)}><Icon name="plus" />Nuevo ingreso</button></div>
    </div>
    <p className="utility-help">Importes recibidos en soles. Las transferencias propias, los préstamos y los reembolsos se registrarán por separado.</p>
    {notice && <p ref={noticeRef} tabIndex={-1} className="utility-notice" role="status">{notice}</p>}
    {catalog.loading || accounts.loading ? <LoadingState label="Cargando categorías y cuentas…" /> : <>
      {catalog.error && <ErrorState message={catalog.error} onRetry={catalog.reload} />}
      {accounts.error && <ErrorState message={accounts.error} onRetry={accounts.reload} />}
      {catalogReady && !available && <p className="utility-notice">{accounts.accounts.length ? <>Crea o reactiva una categoría para registrar ingresos. <Link className="text-link" to="/ingresos/categorias">Administrar categorías</Link></> : "No hay cuentas disponibles. Comprueba que la base esté actualizada."}</p>}
    </>}
    {(editor?.kind === "new" || editor?.kind === "edit") && <IncomeForm key={editor.kind === "edit" ? editor.income.income_id : "new"} income={editor.kind === "edit" ? editor.income : undefined} categories={catalog.categories} accounts={accounts.accounts} onCancel={cancel} onSaved={saved} />}
    {(editor?.kind === "void" || editor?.kind === "restore") && <section className="utility-editor" aria-label={editor.kind === "void" ? "Anular ingreso" : "Restaurar ingreso"}>
      <h2>{editor.kind === "void" ? "Anular ingreso" : "Restaurar ingreso"}</h2>
      <p>{editor.income.source || catalog.categories.find((item) => item.category_id === editor.income.category_id)?.name || "Ingreso"} · {formatMoney(editor.income.amount)} · {formatDate(editor.income.received_date)}.</p>
      <p>{editor.kind === "void" ? "Se excluirá de los totales y análisis. El registro se conserva y se puede restaurar." : "Volverá a contarse como ingreso recibido, conservando su fecha, importe, categoría y cuenta."}</p>
      {actionError && <div className="form-error" role="alert">{actionError}</div>}
      <div className="form-actions"><button className="button button-quiet" autoFocus disabled={busy} type="button" onClick={cancel}>Cancelar</button><button className="button button-primary" disabled={busy} type="button" onClick={() => void changeState(editor.income, editor.kind === "restore")}>{busy ? "Guardando…" : editor.kind === "void" ? "Confirmar anulación" : "Restaurar ingreso"}</button></div>
    </section>}
    <nav className="expense-views" aria-label="Vistas de ingresos">
      <button className="button button-quiet" type="button" disabled={disabled} aria-current={!analysis ? "page" : undefined} onClick={() => changeFilters({ view: "" })}>Movimientos</button>
      <button className="button button-quiet" type="button" disabled={disabled} aria-current={analysis ? "page" : undefined} onClick={() => changeFilters({ view: "analysis" })}>Análisis</button>
    </nav>
    <section className="expense-filters" aria-label="Filtros de ingresos">
      <div className="utility-controls">
        <label className="field"><span>Mes de ingresos</span><input required type="month" min="1900-01" max={todayInLima().slice(0, 7)} disabled={disabled} value={period} onChange={(event) => { const value = event.target.value; if (parsePeriod(value) && value <= todayInLima().slice(0, 7)) changeFilters({ period: value }); }} /></label>
        <label className="field"><span>Filtrar categoría</span><select disabled={disabled || catalog.loading || !!catalog.error} value={categoryId} onChange={(event) => changeFilters({ category_id: event.target.value })}><option value="">Todas las categorías</option>{catalog.categories.map((item) => <option key={item.category_id} value={item.category_id}>{item.name}{!item.is_active ? " (archivada)" : ""}</option>)}</select></label>
        <label className="field"><span>Filtrar cuenta</span><select disabled={disabled || accounts.loading || !!accounts.error} value={accountId} onChange={(event) => changeFilters({ account_id: event.target.value })}><option value="">Todas las cuentas</option>{accounts.accounts.map((item) => <option key={item.account_id} value={item.account_id}>{item.name}</option>)}</select></label>
        {!analysis && <label className="field"><span>Estado de ingresos</span><select disabled={disabled} value={state} onChange={(event) => changeFilters({ state: event.target.value })}><option value="active">Vigentes</option><option value="voided">Anulados</option><option value="all">Todos</option></select></label>}
      </div>
      <form className="expense-search" onSubmit={(event) => { event.preventDefault(); changeFilters({ search: searchDraft.trim() }); }}>
        <label className="field"><span>Buscar procedencia</span><input type="search" maxLength={200} disabled={disabled} value={searchDraft} onChange={(event) => setSearchDraft(event.target.value)} /></label><button className="button button-quiet" type="submit" disabled={disabled}>Buscar</button><button className="button button-quiet" type="button" disabled={disabled} onClick={() => { setNotice(""); setSearchDraft(""); filters.clearFilters(); }}>Limpiar filtros</button>
      </form>
    </section>
    {analysis ? <IncomeAnalysis filters={filters.summaryFilters} /> : loading ? <LoadingState label="Cargando ingresos…" /> : error ? <ErrorState message={error} onRetry={reload} /> : result && <section className="list-panel" aria-label="Historial de ingresos">
      <div className="list-toolbar utility-catalog-toolbar"><h2>Movimientos</h2><span className="results-count">{result.total_count} {result.total_count === 1 ? "ingreso" : "ingresos"}</span></div>
      {result.items.length === 0 ? <EmptyState title="No hay ingresos con estos filtros" message="Selecciona otro mes o registra un ingreso recibido. Los anulados se consultan desde Estado de ingresos." action={!disabled && available && state === "active" ? { label: "Registrar ingreso", onClick: () => openEditor({ kind: "new" }) } : undefined} /> : <div className="expense-days">{[...groups].map(([day, incomes]) => <section className="expense-day" key={day} aria-label={formatDate(day)}>
        <h3>{formatDate(day)}</h3><ul className="utility-history-list">{incomes.map((income) => {
          const category = catalog.categories.find((item) => item.category_id === income.category_id);
          const account = accounts.accounts.find((item) => item.account_id === income.account_id);
          const label = income.source || category?.name || "Sin procedencia";
          return <li className="utility-history-row" key={income.income_id}>
            <div className="utility-row-copy"><strong>{label}</strong><small>{category?.name ?? "Categoría no disponible"} · {account?.name ?? "Cuenta no disponible"}{category && !category.is_active ? " · categoría archivada" : ""}</small>{income.is_voided && <span className="status-badge badge-inactive">Anulado · fuera de totales</span>}{income.notes && <p className="utility-notes">{income.notes}</p>}</div>
            <strong className="utility-history-amount">{formatMoney(income.amount)}</strong>
            <div className="utility-entry-actions">{!income.is_voided && <button className="button button-quiet button-small" type="button" disabled={disabled || !catalogReady} aria-label={`Editar ingreso ${label}`} onClick={(event) => openEditor({ kind: "edit", income }, event.currentTarget)}>Editar</button>}<button className="button button-quiet button-small" type="button" disabled={disabled} aria-label={`${income.is_voided ? "Restaurar" : "Anular"} ingreso ${label}`} onClick={(event) => openEditor({ kind: income.is_voided ? "restore" : "void", income }, event.currentTarget)}>{income.is_voided ? "Restaurar" : "Anular"}</button></div>
          </li>;
        })}</ul>
      </section>)}</div>}
      {result.total_count > 0 && <nav className="expense-pagination" aria-label="Páginas de ingresos"><button className="button button-quiet" type="button" disabled={disabled || page === 1} onClick={() => setPage(page - 1)}>Anterior</button><span>Página {page} de {Math.max(1, Math.ceil(result.total_count / PAGE_SIZE))}</span><button className="button button-quiet" type="button" disabled={disabled || page * PAGE_SIZE >= result.total_count} onClick={() => setPage(page + 1)}>Siguiente</button></nav>}
    </section>}
  </>;
}
