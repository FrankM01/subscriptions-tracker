export function parseAmount(value: string): string | null {
  const normalized = value.trim().replace(",", ".");
  return /^[0-9]{1,7}(\.[0-9]{1,2})?$/.test(normalized) && Number(normalized) > 0 ? normalized : null;
}
