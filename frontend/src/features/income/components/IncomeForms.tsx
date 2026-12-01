import { useRef, useState, type FormEvent } from "react";
import { parseAmount } from "../../../shared/lib/amounts";
import { todayInLima } from "../../../shared/lib/format";
import { useIncomeActions } from "../hooks/actions";
import type { Income, IncomeAccount, IncomeCategory } from "../types";

export function IncomeForm({ income, categories, accounts, onCancel, onSaved }: {
  income?: Income; categories: IncomeCategory[]; accounts: IncomeAccount[];
  onCancel: () => void; onSaved: (income: Income, another: boolean) => void;
}) {
  const [amount, setAmount] = useState(income?.amount ?? "");
  const [receivedDate, setReceivedDate] = useState(income?.received_date ?? todayInLima());
  const [categoryId, setCategoryId] = useState(income?.category_id ?? "");
  const [accountId, setAccountId] = useState(income?.account_id ?? "");
  const [source, setSource] = useState(income?.source ?? "");
  const [notes, setNotes] = useState(income?.notes ?? "");
  const amountInput = useRef<HTMLInputElement>(null);
  const { busy, error, setError, createIncome, updateIncome } = useIncomeActions(income?.income_id ?? "new");
  const title = income ? "Editar ingreso" : "Nuevo ingreso";
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const another = !income && submitter instanceof HTMLButtonElement && submitter.value === "another";
    const normalized = parseAmount(amount);
    if (!normalized) { setError("Ingresa un importe positivo con hasta dos decimales, máximo S/ 9,999,999.99."); return; }
    if (!receivedDate || receivedDate < "1900-01-01" || receivedDate > todayInLima()) { setError("La fecha debe ser entre 1900 y hoy en Lima."); return; }
    const category = categories.find((item) => item.category_id === categoryId);
    if (!category || !category.is_active && categoryId !== income?.category_id) { setError("Selecciona una categoría activa."); return; }
    if (!accounts.some((item) => item.account_id === accountId)) { setError("Selecciona la cuenta donde recibiste el dinero."); return; }
    const input = { amount: normalized, received_date: receivedDate, category_id: categoryId, account_id: accountId,
      source: source.trim() || null, notes: notes.trim() || null };
    const result = income ? await updateIncome(income.income_id, input) : await createIncome(input);
    if (!result.ok) return;
    if (another) { setAmount(""); setCategoryId(""); setAccountId(""); setSource(""); setNotes(""); }
    onSaved(result.data, another);
    if (another) requestAnimationFrame(() => amountInput.current?.focus());
  }
  return <section className="utility-editor" aria-label={title}>
    <h2>{title}</h2>
    <p className="utility-help">Registra el importe neto que ya recibiste, en soles.</p>
    <form onSubmit={(event) => void submit(event)}>
      {error && <div className="form-error" role="alert">{error}</div>}
      <fieldset className="utility-fields form-stack" disabled={busy}>
        <legend className="sr-only">{title}</legend>
        <div className="form-grid">
          <label className="field"><span>Importe recibido (S/)</span><input ref={amountInput} autoFocus required inputMode="decimal" value={amount} placeholder="0.00" onChange={(event) => setAmount(event.target.value)} /></label>
          <label className="field"><span>Fecha de recepción</span><input required type="date" min="1900-01-01" max={todayInLima()} value={receivedDate} onChange={(event) => setReceivedDate(event.target.value)} /></label>
        </div>
        <div className="form-grid">
          <label className="field"><span>Categoría del ingreso</span><select required value={categoryId} onChange={(event) => setCategoryId(event.target.value)}><option value="">Selecciona una categoría</option>{categories.filter((item) => item.is_active || item.category_id === income?.category_id).map((item) => <option key={item.category_id} value={item.category_id}>{item.name}{!item.is_active ? " (archivada)" : ""}</option>)}</select></label>
          <label className="field"><span>Cuenta de destino</span><select required value={accountId} onChange={(event) => setAccountId(event.target.value)}><option value="">Selecciona una cuenta</option>{accounts.map((item) => <option key={item.account_id} value={item.account_id}>{item.name}</option>)}</select></label>
        </div>
        {income && categories.find((item) => item.category_id === income.category_id)?.is_active === false && <p className="utility-notice">La categoría original está archivada. Puedes conservarla al corregir este ingreso.</p>}
        <label className="field"><span>Procedencia (opcional)</span><input maxLength={200} value={source} placeholder="Ej. Mi empleador o Cliente Juan" onChange={(event) => setSource(event.target.value)} /></label>
        <label className="field"><span>Notas (opcional)</span><textarea maxLength={2000} rows={3} value={notes} onChange={(event) => setNotes(event.target.value)} /></label>
        <div className="form-actions expense-form-actions">
          <button className="button button-quiet" type="button" onClick={onCancel}>Cancelar</button>
          {!income && <button className="button button-quiet" type="submit" value="another">Guardar y agregar otro</button>}
          <button className="button button-primary" type="submit" value="save">{busy ? "Guardando…" : "Guardar ingreso"}</button>
        </div>
      </fieldset>
    </form>
  </section>;
}

export function IncomeCategoryForm({ category, onCancel, onSaved }: {
  category?: IncomeCategory; onCancel: () => void; onSaved: () => void;
}) {
  const [name, setName] = useState(category?.name ?? "");
  const { busy, error, setError, createCategory, updateCategory } = useIncomeActions(category?.category_id ?? "new");
  const title = category ? "Renombrar categoría" : "Nueva categoría";
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalized = name.trim().replace(/\s+/g, " ");
    if (!normalized) { setError("Escribe un nombre para la categoría."); return; }
    const result = category ? await updateCategory(category.category_id, { name: normalized }) : await createCategory(normalized);
    if (result.ok) onSaved();
  }
  return <section className="utility-editor" aria-label={title}><h2>{title}</h2>
    <form onSubmit={(event) => void submit(event)}>
      {error && <div className="form-error" role="alert">{error}</div>}
      <fieldset className="utility-fields form-stack" disabled={busy}><legend className="sr-only">{title}</legend>
        <label className="field"><span>Nombre</span><input autoFocus required maxLength={100} value={name} onChange={(event) => setName(event.target.value)} /></label>
        <div className="form-actions"><button className="button button-quiet" type="button" onClick={onCancel}>Cancelar</button><button className="button button-primary" type="submit">{busy ? "Guardando…" : "Guardar nombre"}</button></div>
      </fieldset>
    </form>
  </section>;
}
