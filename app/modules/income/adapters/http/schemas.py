"""Income HTTP commands validate reception dates using Lima's current date."""

from datetime import date
from pydantic import field_validator

from app.modules.income.domain.models import IncomeCreate as Create, IncomeUpdate as Update
from app.modules.income.domain.policies import validate_received_date
from app.shared.domain.dates import today_in_lima


class IncomeCreate(Create):
    @field_validator("received_date")
    @classmethod
    def valid_date(cls, value: date) -> date:
        return validate_received_date(value, today_in_lima())


class IncomeUpdate(Update):
    @field_validator("received_date")
    @classmethod
    def valid_date(cls, value: date | None) -> date | None:
        return validate_received_date(value, today_in_lima()) if value is not None else None
