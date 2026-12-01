"""Monthly cash flow, derived from recorded movements without carrying balances."""
from datetime import date
from decimal import Decimal
from pydantic import BaseModel


class BalanceSummary(BaseModel):
    year: int
    month: int
    start_date: date
    end_date: date
    income_amount: Decimal
    subscriptions_amount: Decimal
    utilities_amount: Decimal
    expenses_amount: Decimal
    debts_amount: Decimal
    outflow_amount: Decimal
    available_amount: Decimal
