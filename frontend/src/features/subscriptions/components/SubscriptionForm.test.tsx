import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { subscriptionApi as api } from "../api";
import { addCalendarDays, todayInLima } from "../../../shared/lib/format";
import type { Subscription } from "../types";
import { SubscriptionFormModal } from "./SubscriptionForm";

vi.mock("../api", () => ({
  subscriptionApi: {
    createSubscription: vi.fn(),
    updateSubscription: vi.fn(),
  },
  ApiError: class ApiError extends Error {},
}));

const inactive: Subscription = {
  subscription_id: "a4ef7850-574a-48ab-aac1-274ce28e6b68",
  name: "Servicio antiguo",
  cost: "9.90",
  billing_cycle: "monthly",
  renewal_date: "2020-01-10",
  is_active: false,
};

beforeEach(() => vi.resetAllMocks());

describe("SubscriptionFormModal", () => {
  it("creates an active subscription with the entered fields", async () => {
    const user = userEvent.setup();
    const onSaved = vi.fn();
    render(<SubscriptionFormModal onClose={vi.fn()} onSaved={onSaved} />);

    await user.type(screen.getByLabelText("Nombre"), "Música");
    await user.type(screen.getByRole("spinbutton"), "12.50");
    fireEvent.change(document.querySelector('input[type="date"]')!, { target: { value: addCalendarDays(todayInLima(), 10) } });
    await user.click(screen.getByRole("button", { name: "Crear suscripción" }));

    await waitFor(() => expect(api.createSubscription).toHaveBeenCalledWith(expect.objectContaining({
      name: "Música",
      cost: "12.5",
      billing_cycle: "monthly",
      is_active: true,
    })));
    expect(onSaved).toHaveBeenCalledOnce();
  });

  it("requires a manually reviewed future date before reactivation", async () => {
    const user = userEvent.setup();
    render(<SubscriptionFormModal subscription={inactive} onClose={vi.fn()} onSaved={vi.fn()} />);

    await user.click(screen.getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: "Guardar cambios" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("revisa y selecciona la próxima fecha");
    expect(api.updateSubscription).not.toHaveBeenCalled();
  });

  it("sends only changed fields so an overdue subscription can be edited", async () => {
    const user = userEvent.setup();
    render(<SubscriptionFormModal subscription={inactive} onClose={vi.fn()} onSaved={vi.fn()} />);

    const nameInput = screen.getByLabelText("Nombre");
    await user.clear(nameInput);
    await user.type(nameInput, "Servicio actualizado");
    await user.click(screen.getByRole("button", { name: "Guardar cambios" }));

    await waitFor(() => expect(api.updateSubscription).toHaveBeenCalledWith(
      inactive.subscription_id,
      { name: "Servicio actualizado" },
    ));
  });

  it("creates an already-paid subscription with separate billing and actual payment dates", async () => {
    const user = userEvent.setup();
    const saved = vi.fn();
    render(<SubscriptionFormModal onClose={vi.fn()} onSaved={saved} />);
    await user.type(screen.getByLabelText("Nombre"), "Música pagada");
    await user.type(screen.getByRole("spinbutton"), "20.00");
    await user.click(screen.getByLabelText(/Ya pagué este período/));
    fireEvent.change(screen.getByLabelText(/Fecha del cobro ya pagado/), { target: { value: "2025-01-31" } });
    fireEvent.change(screen.getByLabelText("Fecha real del pago"), { target: { value: "2025-02-01" } });
    const amount = screen.getByLabelText(/Importe pagado/);
    await user.clear(amount); await user.type(amount, "19.90");
    await user.click(screen.getByRole("button", { name: "Crear suscripción" }));
    await waitFor(() => expect(api.createSubscription).toHaveBeenCalledWith(expect.objectContaining({
      renewal_date: "2025-01-31", cost: "20", billing_cycle: "monthly",
      initial_payment: { paid_date: "2025-02-01", paid_amount: "19.9" },
    })));
    expect(saved).toHaveBeenCalledOnce();
  });

  it("removes paid mode without leaking an initial payment into normal creation", async () => {
    const user = userEvent.setup();
    render(<SubscriptionFormModal onClose={vi.fn()} onSaved={vi.fn()} />);
    await user.type(screen.getByLabelText("Nombre"), "Pendiente");
    await user.type(screen.getByRole("spinbutton"), "15");
    await user.click(screen.getByLabelText(/Ya pagué este período/));
    fireEvent.change(screen.getByLabelText(/Fecha del cobro ya pagado/), { target: { value: "2025-01-31" } });
    await user.click(screen.getByLabelText(/Ya pagué este período/));
    expect(screen.queryByLabelText("Fecha real del pago")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Crear suscripción" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Próxima fecha de cobro/), { target: { value: addCalendarDays(todayInLima(), 5) } });
    await user.click(screen.getByRole("button", { name: "Crear suscripción" }));
    await waitFor(() => expect(api.createSubscription).toHaveBeenCalled());
    expect(vi.mocked(api.createSubscription).mock.calls[0][0]).not.toHaveProperty("initial_payment");
  });

  it("blocks future actual payment dates and does not offer initial payment when editing", async () => {
    const user = userEvent.setup();
    const view = render(<SubscriptionFormModal onClose={vi.fn()} onSaved={vi.fn()} />);
    await user.type(screen.getByLabelText("Nombre"), "Música");
    await user.type(screen.getByRole("spinbutton"), "15");
    await user.click(screen.getByLabelText(/Ya pagué este período/));
    fireEvent.change(screen.getByLabelText(/Fecha del cobro ya pagado/), { target: { value: todayInLima() } });
    fireEvent.change(screen.getByLabelText("Fecha real del pago"), { target: { value: addCalendarDays(todayInLima(), 1) } });
    expect(screen.getByRole("button", { name: "Crear suscripción" })).toBeDisabled();
    expect(api.createSubscription).not.toHaveBeenCalled();
    view.unmount();
    render(<SubscriptionFormModal subscription={inactive} onClose={vi.fn()} onSaved={vi.fn()} />);
    expect(screen.queryByLabelText(/Ya pagué este período/)).not.toBeInTheDocument();
  });
});

it("retains an initial historical payment draft after a conflict and retries it", async () => {
  const { ApiError } = await import("../../../shared/api");
  vi.mocked(api.createSubscription).mockRejectedValueOnce(new ApiError(409, "Revisa el pago inicial"))
    .mockResolvedValueOnce({ ...inactive, is_active: true });
  const saved = vi.fn();
  render(<SubscriptionFormModal onClose={vi.fn()} onSaved={saved} />);
  await userEvent.type(screen.getByLabelText("Nombre"), "Música histórica");
  await userEvent.type(screen.getByLabelText(/^Precio/), "20.10");
  await userEvent.click(screen.getByLabelText(/Ya pagué este período/));
  fireEvent.change(screen.getByLabelText(/^Fecha del cobro ya pagado/), { target: { value: "2025-01-31" } });
  fireEvent.change(screen.getByLabelText("Fecha real del pago"), { target: { value: "2025-02-01" } });
  const amount = screen.getByLabelText(/^Importe pagado/);
  await userEvent.clear(amount); await userEvent.type(amount, "19.90");
  await userEvent.click(screen.getByRole("button", { name: "Crear suscripción" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Revisa el pago inicial");
  expect(screen.getByLabelText(/^Fecha del cobro ya pagado/)).toHaveValue("2025-01-31");
  expect(screen.getByLabelText("Fecha real del pago")).toHaveValue("2025-02-01");
  expect(amount).toHaveValue(19.9); expect(saved).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Crear suscripción" }));
  await waitFor(() => expect(saved).toHaveBeenCalledOnce());
  expect(api.createSubscription).toHaveBeenCalledTimes(2);
});

it("reactivates only after a reviewed future date and sends just the changed fields", async () => {
  const date = addCalendarDays(todayInLima(), 10);
  vi.mocked(api.updateSubscription).mockResolvedValueOnce({ ...inactive, is_active: true, renewal_date: date });
  const saved = vi.fn();
  render(<SubscriptionFormModal subscription={inactive} onClose={vi.fn()} onSaved={saved} />);
  await userEvent.click(screen.getByRole("checkbox"));
  fireEvent.change(screen.getByLabelText(/^Próxima fecha de cobro/), { target: { value: date } });
  await userEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
  await waitFor(() => expect(saved).toHaveBeenCalledOnce());
  expect(api.updateSubscription).toHaveBeenCalledWith(inactive.subscription_id, { renewal_date: date, is_active: true });
});

it("keeps metadata edits on an overdue subscription after an update conflict", async () => {
  const { ApiError } = await import("../../../shared/api");
  vi.mocked(api.updateSubscription).mockRejectedValueOnce(new ApiError(409, "La suscripción cambió"));
  const saved = vi.fn();
  render(<SubscriptionFormModal subscription={inactive} onClose={vi.fn()} onSaved={saved} />);
  await userEvent.clear(screen.getByLabelText("Nombre"));
  await userEvent.type(screen.getByLabelText("Nombre"), "Borrador conservado");
  await userEvent.click(screen.getByRole("button", { name: "Guardar cambios" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("La suscripción cambió");
  expect(screen.getByLabelText("Nombre")).toHaveValue("Borrador conservado");
  expect(api.updateSubscription).toHaveBeenCalledWith(inactive.subscription_id, { name: "Borrador conservado" });
  expect(saved).not.toHaveBeenCalled();
});
