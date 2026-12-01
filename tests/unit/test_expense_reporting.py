"""Monthly expense reporting from neutral snapshot rows and an explicit date."""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.expenses.domain.models import ExpenseFilters
from app.modules.expenses.domain.reporting import ExpenseReportRow, monthly_summary


@pytest.mark.parametrize("year,month,today,days", [
    (2032, 2, date(2032, 3, 1), 29), (2031, 2, date(2032, 3, 1), 28),
    (2032, 3, date(2032, 3, 5), 5), (2032, 4, date(2032, 3, 5), 0),
    (9999, 12, date.max, 31),
])
def test_empty_leap_current_future_and_last_possible_months(year, month, today, days):
    result = monthly_summary(ExpenseFilters(year=year, month=month), [], today)
    assert result.count == 0 and result.total_amount == Decimal("0.00")
    assert result.categories == result.subcategories == [] and len(result.days) == days
    assert all(row.total_amount == row.cumulative_amount == Decimal("0.00") for row in result.days)


def test_exact_groups_optional_subcategory_ties_zero_days_and_cumulative_amounts():
    food, transport, breakfast, lunch = [str(uuid4()) for _ in range(4)]
    rows = [
        ExpenseReportRow(food, lunch, date(2032, 2, 1), 10, "Alimentación", "Almuerzo"),
        ExpenseReportRow(food, breakfast, date(2032, 2, 1), 20, "Alimentación", "Desayuno"),
        ExpenseReportRow(transport, None, date(2032, 2, 3), 30, "Transporte", None),
        ExpenseReportRow(food, lunch, date(2032, 2, 3), 1, "Alimentación", "Almuerzo"),
    ]
    result = monthly_summary(ExpenseFilters(year=2032, month=2), rows, date(2032, 2, 4))
    assert result.count == 4 and result.total_amount == Decimal("0.61")
    assert [(group.category_name, group.count, group.total_amount) for group in result.categories] == [
        ("Alimentación", 3, Decimal("0.31")), ("Transporte", 1, Decimal("0.30")),
    ]
    assert [(group.subcategory_name, group.total_amount) for group in result.subcategories] == [
        (None, Decimal("0.30")), ("Desayuno", Decimal("0.20")), ("Almuerzo", Decimal("0.11")),
    ]
    assert [row.total_amount for row in result.days] == [Decimal("0.30"), Decimal("0.00"), Decimal("0.31"), Decimal("0.00")]
    assert [row.cumulative_amount for row in result.days] == [Decimal("0.30"), Decimal("0.30"), Decimal("0.61"), Decimal("0.61")]
    assert sum(group.total_amount for group in result.categories) == result.total_amount
    assert sum(group.total_amount for group in result.subcategories) == result.total_amount
    tied = monthly_summary(ExpenseFilters(year=2032, month=2), rows[:3], date(2032, 3, 1))
    assert [group.category_name for group in tied.categories] == ["Alimentación", "Transporte"]
