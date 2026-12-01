from calendar import monthrange
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from app.modules.balance.application.ports import BalanceStore
from app.modules.balance.domain.models import BalanceSummary
from app.shared.domain.dates import today_in_lima
from app.shared.domain.errors import InvalidOperationError


class BalanceService:
    def __init__(self, store: BalanceStore, *, clock: Callable[[], date] = today_in_lima) -> None:
        self._store, self._clock = store, clock

    def summary(self, year: int, month: int) -> BalanceSummary:
        today = self._clock()
        if not 1900 <= year <= 9999 or not 1 <= month <= 12:
            raise InvalidOperationError("Selecciona un mes válido desde enero de 1900.")
        start = date(year, month, 1)
        if start > today:
            raise InvalidOperationError("El saldo solo está disponible para el mes actual o anteriores.")
        end = min(today, date(year, month, monthrange(year, month)[1]))
        totals = self._store.totals(start, end)
        income = totals['income']
        outflow = sum(totals[name] for name in ('subscriptions', 'utilities', 'expenses', 'debts'))
        def money(cents: int) -> Decimal:
            return (Decimal(cents) / 100).quantize(Decimal('0.01'))
        return BalanceSummary(year=year, month=month, start_date=start, end_date=end,
            income_amount=money(income), outflow_amount=money(outflow), available_amount=money(income-outflow),
            subscriptions_amount=money(totals['subscriptions']), utilities_amount=money(totals['utilities']),
            expenses_amount=money(totals['expenses']), debts_amount=money(totals['debts']))
