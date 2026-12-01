import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { ApiError } from "../../../shared/api";
import { subscriptionApi } from "../api";
import { renewalFixture, subscriptionFixture } from "../fixtures";
import { RenewalConfirmationModal } from "./RenewalConfirmationModal";

afterEach(() => vi.restoreAllMocks());

it("retains the expected period and entered payment after a conflict without duplicate submissions", async () => {
  let fail!: (error: Error) => void;
  const confirm = vi.spyOn(subscriptionApi, "confirmRenewal").mockReturnValueOnce(new Promise((_, reject) => { fail = reject; }));
  const saved = vi.fn();
  render(<RenewalConfirmationModal subscription={subscriptionFixture()} onClose={vi.fn()} onSaved={saved} />);
  fireEvent.change(screen.getByLabelText("Fecha en que pagaste"), { target: { value: "2025-02-01" } });
  fireEvent.change(screen.getByLabelText(/Importe pagado/), { target: { value: "19.90" } });
  const form = screen.getByLabelText(/Importe pagado/).closest("form")!;
  fireEvent.submit(form); fireEvent.submit(form);
  expect(confirm).toHaveBeenCalledExactlyOnceWith("music", { scheduled_date: "2025-01-31", paid_date: "2025-02-01", paid_amount: "19.90" });
  expect(screen.getByRole("button", { name: "Registrando…" })).toBeDisabled();
  await act(async () => fail(new ApiError(409, "El período cambió")));
  expect(screen.getByRole("alert")).toHaveTextContent("El período cambió");
  expect(screen.getByLabelText("Fecha en que pagaste")).toHaveValue("2025-02-01");
  expect(screen.getByLabelText(/Importe pagado/)).toHaveValue(19.9);
  expect(saved).not.toHaveBeenCalled();
});

it("reports successful renewal to its parent after saving the expected period", async () => {
  const confirm = vi.spyOn(subscriptionApi, "confirmRenewal").mockResolvedValue(renewalFixture());
  const saved = vi.fn();
  render(<RenewalConfirmationModal subscription={subscriptionFixture()} onClose={vi.fn()} onSaved={saved} />);
  fireEvent.change(screen.getByLabelText("Fecha en que pagaste"), { target: { value: "2025-02-01" } });
  await userEvent.click(screen.getByRole("button", { name: "Confirmar cobro" }));
  await waitFor(() => expect(saved).toHaveBeenCalledOnce());
  expect(confirm).toHaveBeenCalledWith("music", expect.objectContaining({ scheduled_date: "2025-01-31", paid_date: "2025-02-01" }));
});
