export function parsePeriod(value: string | null): { year: number; month: number } | null {
  if (!value || !/^[0-9]{4}-(0[1-9]|1[0-2])$/.test(value)) return null;
  const [year, month] = value.split("-").map(Number);
  return year >= 1900 ? { year, month } : null;
}

export function formatPeriod(period: string): string {
  const parsed = parsePeriod(period);
  if (!parsed) return period;
  return new Intl.DateTimeFormat("es-PE", { month: "long", year: "numeric", timeZone: "UTC" })
    .format(new Date(Date.UTC(parsed.year, parsed.month - 1, 1)));
}
