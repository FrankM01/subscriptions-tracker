import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "../../../shared/api";
import { utilityApi } from "../api";
import type { UtilityEntry } from "../types";
import { UtilityForm, UtilityEntryForm, UtilityPaymentForm } from "./UtilityForms";
const entry: UtilityEntry = { entry_id: "entry", utility_id: "light", year: 2025, month: 11, amount: "40.00", paid_date: null, due_date: null, notes: null, status: "pending" };
afterEach(() => { cleanup(); vi.restoreAllMocks(); });
it("retains catalog drafts after failure and retries trimmed values", async () => {
  const save = vi.spyOn(utilityApi, "createUtility").mockRejectedValueOnce(new ApiError(409, "Duplicado")).mockResolvedValueOnce({ utility_id: "light", name: "Luz", provider: null, is_active: true });
  const saved = vi.fn();
  render(<UtilityForm onCancel={vi.fn()} onSaved={saved} />);
  await userEvent.type(screen.getByLabelText("Nombre del servicio"), " Luz ");
  await userEvent.click(screen.getByRole("button", { name: "Crear servicio" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Duplicado");
  expect(screen.getByLabelText("Nombre del servicio")).toHaveValue(" Luz "); expect(saved).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Crear servicio" }));
  expect(save).toHaveBeenLastCalledWith({ name: "Luz", provider: null }); expect(saved).toHaveBeenCalledTimes(1);
});
it("corrects a pending record without sending a payment date", async () => {
  const save = vi.spyOn(utilityApi, "updateUtilityEntry").mockResolvedValue(entry);
  render(<UtilityEntryForm utilityId="light" period="2025-11" entry={entry} onCancel={vi.fn()} onSaved={vi.fn()} />);
  expect(screen.queryByLabelText("Fecha real del pago")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Guardar registro" }));
  expect(save).toHaveBeenCalledWith("light", "entry", { year: 2025, month: 11, amount: "40.00", due_date: null, notes: null });
});
it("keeps a corrected paid record paid and preserves its draft on conflict", async () => {
  const save = vi.spyOn(utilityApi, "updateUtilityEntry").mockRejectedValue(new ApiError(409, "Período duplicado"));
  render(<UtilityEntryForm utilityId="light" period="2025-11" entry={{ ...entry, status: "paid", paid_date: "2025-12-02" }} onCancel={vi.fn()} onSaved={vi.fn()} />);
  const amount = screen.getByLabelText("Mi monto (S/)");
  await userEvent.clear(amount); await userEvent.type(amount, "42,30");
  await userEvent.click(screen.getByRole("button", { name: "Guardar registro" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Período duplicado");
  expect(amount).toHaveValue("42,30");
  expect(save).toHaveBeenCalledWith("light", "entry", expect.objectContaining({ amount: "42.30", paid_date: "2025-12-02" }));
  expect(screen.getByLabelText("Fecha real del pago")).toHaveValue("2025-12-02");
});
it("confirms the actual amount and date independently of the service month", async () => {
  const confirm = vi.spyOn(utilityApi, "confirmUtilityPayment").mockResolvedValue(entry);
  const saved = vi.fn(); render(<UtilityPaymentForm utilityId="light" entry={entry} onCancel={vi.fn()} onSaved={saved} />);
  const amount = screen.getByLabelText("Monto que pagué (S/)");
  await userEvent.clear(amount); await userEvent.type(amount, "39,90");
  fireEvent.change(screen.getByLabelText("Fecha real del pago"), { target: { value: "2025-12-02" } });
  await userEvent.click(screen.getByRole("button", { name: "Guardar pago" }));
  expect(confirm).toHaveBeenCalledWith("light", "entry", { amount: "39.90", paid_date: "2025-12-02" }); expect(saved).toHaveBeenCalledTimes(1);
});
it("does not deliver a previous editor's save callback after unmount", async () => {
  let finish!: (value: UtilityEntry) => void;
  vi.spyOn(utilityApi, "confirmUtilityPayment").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
  const saved = vi.fn(); const { unmount } = render(<UtilityPaymentForm utilityId="light" entry={entry} onCancel={vi.fn()} onSaved={saved} />);
  const form = within(screen.getByRole("region", { name: "Confirmar pago" }));
  await userEvent.click(form.getByRole("button", { name: "Guardar pago" }));
  unmount(); await act(async () => finish(entry)); expect(saved).not.toHaveBeenCalled();
});
it.each(["0", "-1", "1.234", "10000000"])("rejects invalid contribution %s without a write", async (amount) => {
  const save = vi.spyOn(utilityApi, "createUtilityEntry");
  render(<UtilityEntryForm utilityId="light" period="2025-11" onCancel={vi.fn()} onSaved={vi.fn()} />);
  await userEvent.type(screen.getByLabelText("Mi monto (S/)"), amount);
  await userEvent.click(screen.getByRole("button", { name: "Registrar monto" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Ingresa tu monto mayor a cero"); expect(save).not.toHaveBeenCalled();
});
