import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "../../../shared/api";
import { debtApi } from "../api";
import { debtFixture } from "../fixtures";
import { DebtForm, DebtPaymentForm } from "./DebtForms";

afterEach(() => vi.restoreAllMocks());

it("keeps a rejected new agreement draft ready for retry", async () => {
  const create = vi.spyOn(debtApi, "createDebt").mockRejectedValueOnce(new ApiError(409, "Revisa el acuerdo"))
    .mockResolvedValueOnce(debtFixture());
  const saved = vi.fn();
  render(<DebtForm onCancel={vi.fn()} onSaved={saved} />);
  await userEvent.type(screen.getByLabelText("Nombre de la deuda"), "Estudios");
  await userEvent.type(screen.getByLabelText("Persona a quien debo"), "Ana");
  await userEvent.type(screen.getByLabelText(/^Importe de cada cuota/), "20,10");
  fireEvent.change(screen.getByLabelText(/^Primer vencimiento pendiente/), { target: { value: "2025-01-13" } });
  await userEvent.click(screen.getByRole("button", { name: "Crear deuda" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Revisa el acuerdo");
  expect(screen.getByLabelText("Nombre de la deuda")).toHaveValue("Estudios");
  expect(screen.getByLabelText(/^Importe de cada cuota/)).toHaveValue("20,10");
  expect(saved).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Crear deuda" }));
  await waitFor(() => expect(saved).toHaveBeenCalledOnce());
  expect(create).toHaveBeenCalledTimes(2);
  expect(create.mock.calls[1][0].installment_amount).toBe("20.10");
});

it("retains failed metadata edits without exposing a locked schedule", async () => {
  const update = vi.spyOn(debtApi, "updateDebt").mockRejectedValue(new ApiError(409, "El acuerdo cambió"));
  const saved = vi.fn();
  render(<DebtForm debt={debtFixture("loan", { schedule_editable: false })} onCancel={vi.fn()} onSaved={saved} />);
  await userEvent.type(screen.getByLabelText("Notas (opcional)"), "Borrador conservado");
  await userEvent.click(screen.getByRole("button", { name: "Guardar deuda" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("El acuerdo cambió");
  expect(screen.getByLabelText("Notas (opcional)")).toHaveValue("Borrador conservado");
  expect(screen.queryByLabelText(/^Importe de cada cuota/)).not.toBeInTheDocument();
  expect(update).toHaveBeenCalledWith("loan", { name: "Préstamo estudios", creditor: "Ana", notes: "Borrador conservado" });
  expect(saved).not.toHaveBeenCalled();
});

it("rejects an invalid local installment amount without calling the API", async () => {
  const update = vi.spyOn(debtApi, "updateDebt");
  render(<DebtForm debt={debtFixture()} onCancel={vi.fn()} onSaved={vi.fn()} />);
  fireEvent.change(screen.getByLabelText(/^Importe de cada cuota/), { target: { value: "1.001" } });
  await userEvent.click(screen.getByRole("button", { name: "Guardar deuda" }));
  expect(screen.getByRole("alert")).toHaveTextContent("dos decimales");
  expect(update).not.toHaveBeenCalled();
});

it("rejects future payment dates and preserves the selected date", () => {
  const confirm = vi.spyOn(debtApi, "confirmDebtPayment");
  render(<DebtPaymentForm debtId="loan" installment={debtFixture().installments[0]} onCancel={vi.fn()} onSaved={vi.fn()} />);
  const date = screen.getByLabelText("Fecha real del pago");
  fireEvent.change(date, { target: { value: "2999-01-01" } });
  fireEvent.submit(date.closest("form")!);
  expect(screen.getByRole("alert")).toHaveTextContent("hoy o una fecha anterior");
  expect(date).toHaveValue("2999-01-01");
  expect(confirm).not.toHaveBeenCalled();
});
