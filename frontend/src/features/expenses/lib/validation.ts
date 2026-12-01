import { ApiError } from "../../../shared/api";

export function expenseError(error: unknown): string {
  return error instanceof ApiError ? error.message : "No se pudo guardar. Intenta nuevamente.";
}

export function expenseQuantity(value: string): string | null {
  const normalized = value.trim().replace(",", ".");
  return /^[0-9]{1,6}(\.[0-9]{1,3})?$/.test(normalized) && Number(normalized) > 0 ? normalized : null;
}
