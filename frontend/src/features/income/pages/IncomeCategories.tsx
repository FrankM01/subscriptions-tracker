import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { IncomeCategoryForm } from "../components/IncomeForms";
import { useIncomeCategories } from "../hooks/queries";
import { useIncomeActions } from "../hooks/actions";
import { EmptyState, ErrorState, LoadingState } from "../../../shared/ui/Feedback";
import { Icon } from "../../../shared/ui/Icon";
import type { IncomeCategory } from "../types";

export function IncomeCategories() {
  const catalog = useIncomeCategories();
  const [editor, setEditor] = useState<{ category?: IncomeCategory } | null>(null);
  const { busy, error, setError, updateCategory } = useIncomeActions("categories");
  const [notice, setNotice] = useState("");
  const noticeRef = useRef<HTMLParagraphElement>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const disabled = !!editor || busy || catalog.loading || !!catalog.error;
  function edit(category?: IncomeCategory, trigger?: HTMLButtonElement) {
    setNotice(""); setError(""); triggerRef.current = trigger ?? null; setEditor({ category });
  }
  function cancel() { setEditor(null); requestAnimationFrame(() => triggerRef.current?.focus()); }
  function saved() {
    setEditor(null); setNotice("Categoría guardada."); catalog.reload();
    requestAnimationFrame(() => noticeRef.current?.focus());
  }
  async function toggle(category: IncomeCategory) {
    setNotice("");
    const result = await updateCategory(category.category_id, { is_active: !category.is_active });
    if (result.ok) {
      setNotice(`Categoría ${category.is_active ? "archivada" : "reactivada"}. Los ingresos históricos se conservan.`);
      catalog.reload(); requestAnimationFrame(() => noticeRef.current?.focus());
    }
  }
  return <>
    <Link className="back-link" to="/ingresos">Volver a ingresos</Link>
    <div className="page-heading"><div><h1>Categorías de ingresos</h1><p>Clasifica tu sueldo, trabajos extras y otras ganancias.</p></div><button className="button button-primary" type="button" disabled={disabled} onClick={(event) => edit(undefined, event.currentTarget)}><Icon name="plus" />Nueva categoría</button></div>
    <p className="utility-help">Archivar impide nuevas asignaciones, pero conserva los ingresos y sus importes históricos.</p>
    {notice && <p ref={noticeRef} tabIndex={-1} className="utility-notice" role="status">{notice}</p>}
    {error && <div className="form-error" role="alert">{error}</div>}
    {editor && <IncomeCategoryForm key={editor.category?.category_id ?? "new"} category={editor.category} onCancel={cancel} onSaved={saved} />}
    {catalog.loading ? <LoadingState label="Cargando categorías…" /> : catalog.error ? <ErrorState message={catalog.error} onRetry={catalog.reload} /> : catalog.categories.length === 0 ? <EmptyState title="Aún no hay categorías" message="Crea una categoría para comenzar a registrar ingresos." /> : <section className="list-panel" aria-label="Catálogo de categorías de ingresos"><ul className="expense-category-list">{catalog.categories.map((category) => <li key={category.category_id}>
      <div className="expense-category-heading"><div className="utility-row-copy"><h2>{category.name}</h2><small>{category.is_active ? "Activa" : "Archivada"}</small></div><div className="utility-entry-actions"><button className="button button-quiet button-small" type="button" disabled={disabled} aria-label={`Renombrar categoría ${category.name}`} onClick={(event) => edit(category, event.currentTarget)}>Renombrar</button><button className="button button-quiet button-small" type="button" disabled={disabled} aria-label={`${category.is_active ? "Archivar" : "Reactivar"} categoría ${category.name}`} onClick={() => void toggle(category)}>{category.is_active ? "Archivar" : "Reactivar"}</button></div></div>
    </li>)}</ul></section>}
  </>;
}
