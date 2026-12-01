export function renewalStatus(alert: { days_until_renewal: number }): string {
  if (alert.days_until_renewal < 0) {
    const days = Math.abs(alert.days_until_renewal);
    return `Vencida hace ${days} ${days === 1 ? "día" : "días"}`;
  }
  if (alert.days_until_renewal === 0) return "Vence hoy";
  return `En ${alert.days_until_renewal} días`;
}
