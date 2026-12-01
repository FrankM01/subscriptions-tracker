import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { subscriptionApi, type Subscription, type RenewalEntry } from "../features/subscriptions";
import { ApiError } from "../shared/api";

let subscriptions: Subscription[];
let history: RenewalEntry[];
beforeEach(() => {
  subscriptions = [{ subscription_id: "music", name: "Música", cost: "20.10", billing_cycle: "monthly", renewal_date: "2025-01-31", is_active: true }];
  history = [];
  vi.spyOn(subscriptionApi, "listSubscriptions").mockImplementation(async () => structuredClone(subscriptions));
  vi.spyOn(subscriptionApi, "listRenewals").mockImplementation(async () => structuredClone(history));
});
afterEach(() => { vi.restoreAllMocks(); window.history.replaceState({}, "", "/"); });
function open(path = "/suscripciones/music") { window.history.replaceState({}, "", path); render(<App />); }

it("reloads renewal history and pending date, undoes explicitly and navigates after a 204 deletion", async () => {
  const confirm = vi.spyOn(subscriptionApi, "confirmRenewal").mockImplementation(async (_id, input) => {
    const entry = { renewal_id: 1, subscription_id: "music", scheduled_date: input.scheduled_date,
      paid_date: input.paid_date!, paid_amount: input.paid_amount! };
    history = [entry]; subscriptions[0].renewal_date = "2025-02-28"; return entry;
  });
  const undo = vi.spyOn(subscriptionApi, "undoRenewal").mockImplementation(async () => {
    history = []; subscriptions[0].renewal_date = "2025-01-31"; return subscriptions[0];
  });
  const remove = vi.spyOn(subscriptionApi, "deleteSubscription").mockImplementation(async () => { subscriptions = []; history = []; });
  open(); await screen.findByRole("heading", { name: "Música" });
  await userEvent.click(screen.getByRole("button", { name: "Confirmar cobro" }));
  fireEvent.change(screen.getByLabelText("Fecha en que pagaste"), { target: { value: "2025-02-01" } });
  const dialog = screen.getByRole("dialog");
  await userEvent.click(within(dialog).getByRole("button", { name: "Confirmar cobro" }));
  await screen.findByRole("button", { name: "Deshacer último" });
  expect(confirm).toHaveBeenCalledWith("music", expect.objectContaining({ scheduled_date: "2025-01-31" }));
  expect(screen.getByText("28 de febrero de 2025")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Deshacer último" }));
  expect(undo).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Deshacer cobro" }));
  await screen.findByText("Aún no hay pagos registrados");
  expect(screen.getByText("31 de enero de 2025")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Eliminar" }));
  expect(remove).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Eliminar definitivamente" }));
  await screen.findByRole("heading", { name: "Suscripciones" });
  expect(window.location.pathname).toBe("/suscripciones");
  expect(await screen.findByText("Empieza con tu primera suscripción")).toBeInTheDocument();
});

it("filters the list and keeps a failed deletion available for retry", async () => {
  subscriptions.push({ ...subscriptions[0], subscription_id: "inactive", name: "Archivada", is_active: false });
  const remove = vi.spyOn(subscriptionApi, "deleteSubscription").mockRejectedValueOnce(new ApiError(409, "No se pudo eliminar ahora"))
    .mockImplementationOnce(async () => { subscriptions = subscriptions.filter((row) => row.subscription_id !== "music"); });
  open("/suscripciones"); await screen.findByRole("link", { name: "Ver detalle de Música" });
  await userEvent.click(screen.getByRole("tab", { name: /Inactivas/ }));
  expect(screen.queryByRole("link", { name: "Ver detalle de Música" })).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Ver detalle de Archivada" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("tab", { name: /Todas/ }));
  await userEvent.click(screen.getByRole("button", { name: "Eliminar Música" }));
  await userEvent.click(screen.getByRole("button", { name: "Eliminar definitivamente" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("No se pudo eliminar ahora");
  expect(screen.getByRole("dialog", { name: "Eliminar suscripción" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Eliminar definitivamente" }));
  await waitFor(() => expect(screen.queryByRole("link", { name: "Ver detalle de Música" })).not.toBeInTheDocument());
  expect(remove).toHaveBeenCalledTimes(2);
});

it("retries missing details while retaining a return link", async () => {
  vi.mocked(subscriptionApi.listRenewals).mockRejectedValueOnce(new ApiError(404, "Missing history"));
  open();
  expect(await screen.findByRole("alert")).toHaveTextContent("No encontramos esta suscripción.");
  expect(screen.getByRole("link", { name: /Volver a suscripciones/ })).toHaveAttribute("href", "/suscripciones");
  await userEvent.click(screen.getByRole("button", { name: "Reintentar" }));
  expect(await screen.findByRole("heading", { name: "Música" })).toBeInTheDocument();
});

it("does not close a new subscription editor when an earlier confirmation finishes", async () => {
  subscriptions.push({ ...subscriptions[0], subscription_id: "video", name: "Video" });
  let finish!: (entry: RenewalEntry) => void;
  vi.spyOn(subscriptionApi, "confirmRenewal").mockReturnValue(new Promise((resolve) => { finish = resolve; }));
  open(); await screen.findByRole("heading", { name: "Música" });
  await userEvent.click(screen.getByRole("button", { name: "Confirmar cobro" }));
  await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Confirmar cobro" }));
  await act(async () => { window.history.pushState({}, "", "/suscripciones/video"); window.dispatchEvent(new PopStateEvent("popstate")); });
  await screen.findByRole("heading", { name: "Video" });
  await userEvent.click(screen.getByRole("button", { name: "Editar" }));
  await userEvent.type(screen.getByLabelText("Nombre"), " en edición");
  await act(async () => finish({ renewal_id: 1, subscription_id: "music", scheduled_date: "2025-01-31", paid_date: "2025-02-01", paid_amount: "20.10" }));
  expect(screen.getByRole("dialog", { name: "Editar suscripción" })).toBeInTheDocument();
  expect(screen.getByLabelText("Nombre")).toHaveValue("Video en edición");
  expect(subscriptionApi.listSubscriptions).toHaveBeenCalledTimes(2);
});
