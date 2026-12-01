"""Exact monthly groups and daily series without ORM or HTTP dependencies."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import TypeVar
from uuid import UUID

from app.modules.expenses.domain.models import ExpenseDayTotal, ExpenseFilters, ExpenseGroupTotal, ExpenseMonthlySummary


@dataclass(frozen=True)
class ExpenseReportRow:
    category_id: str
    subcategory_id: str | None
    expense_date: date
    total_amount_cents: int
    category_name: str
    subcategory_name: str | None


def money(value: int) -> Decimal:
    return (Decimal(value) / 100).quantize(Decimal("0.01"))


K = TypeVar("K")


def add_group_total(
    groups: dict[K, ExpenseGroupTotal], key: K, row: ExpenseReportRow,
    category_name: str, subcategory_id: str | None = None, subcategory_name: str | None = None,
) -> None:
    if key not in groups:
        groups[key] = ExpenseGroupTotal(
            category_id=UUID(row.category_id), category_name=category_name,
            subcategory_id=UUID(subcategory_id) if subcategory_id else None,
            subcategory_name=subcategory_name, count=0, total_amount=Decimal("0.00"),
        )
    groups[key].count += 1
    groups[key].total_amount += money(row.total_amount_cents)


def monthly_summary(filters: ExpenseFilters, rows: list[ExpenseReportRow], today: date) -> ExpenseMonthlySummary:
    categories: dict[str, ExpenseGroupTotal] = {}
    subcategories: dict[tuple[str, str | None], ExpenseGroupTotal] = {}
    per_day: dict[date, tuple[int, int]] = {}
    total_cents = 0
    count = 0
    for row in rows:
        total_cents += row.total_amount_cents
        count += 1
        add_group_total(categories, row.category_id, row, row.category_name)
        add_group_total(subcategories, (row.category_id, row.subcategory_id), row,
                        row.category_name, row.subcategory_id, row.subcategory_name)
        daily_count, daily_cents = per_day.get(row.expense_date, (0, 0))
        per_day[row.expense_date] = daily_count + 1, daily_cents + row.total_amount_cents
    days = []
    current = date(filters.year, filters.month, 1)
    last = min(today, date(filters.year, filters.month, monthrange(filters.year, filters.month)[1]))
    cumulative = 0
    while current <= last:
        daily_count, daily_cents = per_day.get(current, (0, 0))
        cumulative += daily_cents
        days.append(ExpenseDayTotal(expense_date=current, count=daily_count,
                                   total_amount=money(daily_cents), cumulative_amount=money(cumulative)))
        if current == last:
            break
        current += timedelta(days=1)
    return ExpenseMonthlySummary(
        year=filters.year, month=filters.month, count=count, total_amount=money(total_cents), days=days,
        categories=sorted(categories.values(), key=lambda group: (-group.total_amount, group.category_name)),
        subcategories=sorted(subcategories.values(), key=lambda group: (-group.total_amount, group.category_name, group.subcategory_name or "")),
    )
