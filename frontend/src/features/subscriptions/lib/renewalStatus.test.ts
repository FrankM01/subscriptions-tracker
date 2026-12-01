import { expect, it } from "vitest";
import { renewalStatus } from "./renewalStatus";

it("labels overdue, due today, and upcoming renewals", () => {
    expect(renewalStatus({ days_until_renewal: -3 })).toBe("Vencida hace 3 días");
    expect(renewalStatus({ days_until_renewal: 0 })).toBe("Vence hoy");
    expect(renewalStatus({ days_until_renewal: 5 })).toBe("En 5 días");
  });
