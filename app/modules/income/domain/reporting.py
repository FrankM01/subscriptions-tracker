"""Neutral reporting snapshot shared by persistence and income calculations."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from app.modules.income.domain.models import (
    IncomeAccountTotal, IncomeCategoryTotal, IncomeComparison, IncomeDayTotal,
    IncomeFilters, IncomeMonthlySummary,
)
from app.modules.income.domain.policies import comparison_periods


@dataclass(frozen=True)
class IncomeReportRow:
    category_id: str
    category_name: str
    account_id: str
    account_name: str
    received_date: date
    amount_cents: int


def money(cents: int) -> Decimal:
    return (Decimal(cents) / 100).quantize(Decimal("0.01"))


def monthly_summary(filters: IncomeFilters, rows: list[IncomeReportRow], today: date) -> IncomeMonthlySummary:
    start, end, previous_start, previous_end = comparison_periods(filters.year, filters.month, today)
    current = [row for row in rows if start <= row.received_date <= end]
    categories: dict[str, IncomeCategoryTotal] = {}
    accounts: dict[str, IncomeAccountTotal] = {}
    per_day: dict[date, tuple[int, int]] = {}
    total = 0
    for row in current:
        total += row.amount_cents
        count, cents = per_day.get(row.received_date, (0, 0))
        per_day[row.received_date] = count + 1, cents + row.amount_cents
        if row.category_id not in categories:
            categories[row.category_id] = IncomeCategoryTotal(
                category_id=UUID(row.category_id), category_name=row.category_name,
                count=0, total_amount=money(0),
            )
        if row.account_id not in accounts:
            accounts[row.account_id] = IncomeAccountTotal(
                account_id=UUID(row.account_id), account_name=row.account_name,
                count=0, total_amount=money(0),
            )
        for group in (categories[row.category_id], accounts[row.account_id]):
            group.count += 1
            group.total_amount += money(row.amount_cents)
    days = []
    cumulative = 0
    day = start
    while day <= end:
        count, cents = per_day.get(day, (0, 0))
        cumulative += cents
        days.append(IncomeDayTotal(received_date=day, count=count, total_amount=money(cents),
                                   cumulative_amount=money(cumulative)))
        if day == end:  # Safe even at date.max.
            break
        day += timedelta(days=1)
    previous = (sum(row.amount_cents for row in rows
                    if previous_start <= row.received_date <= previous_end)
                if previous_start is not None and previous_end is not None else None)
    difference = total - previous if previous is not None else None
    percentage = ((Decimal(total - previous) * 100 / Decimal(previous)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP,
    ) if previous else None)
    return IncomeMonthlySummary(
        year=filters.year, month=filters.month, count=len(current), total_amount=money(total),
        categories=sorted(categories.values(), key=lambda item: (item.category_name.casefold(), str(item.category_id))),
        accounts=sorted(accounts.values(), key=lambda item: (item.account_name.casefold(), str(item.account_id))),
        days=days, comparison=IncomeComparison(
            current_start=start, current_end=end, previous_start=previous_start, previous_end=previous_end,
            current_amount=money(total), previous_amount=money(previous) if previous is not None else None,
            difference_amount=money(difference) if difference is not None else None, percentage_change=percentage,
        ),
    )
