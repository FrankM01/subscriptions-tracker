"""Received income contracts; no balances, transfers or expected payments."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.shared.domain.dates import today_in_lima

IncomeAmount = Annotated[Decimal, Field(gt=0, decimal_places=2, max_digits=9)]
IncomeState = Literal["active", "voided", "all"]


class IncomeCategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(max_length=100)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("El nombre de la categoría no puede estar vacío.")
        return value


class IncomeCategory(IncomeCategoryCreate):
    category_id: UUID
    is_active: bool = True


class IncomeCategoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=100)
    is_active: bool | None = Field(default=None, strict=True)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return IncomeCategoryCreate.normalize_name(value) if value is not None else None

    @model_validator(mode="after")
    def valid_patch(self) -> "IncomeCategoryUpdate":
        if not self.model_fields_set or any(getattr(self, key) is None for key in self.model_fields_set):
            raise ValueError("Incluye nombre o estado; no admiten null.")
        return self


class IncomeAccount(BaseModel):
    account_id: UUID
    name: str


def normalize_optional_text(value: str | None) -> str | None:
    return (value.strip() or None) if value is not None else None


class IncomeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: IncomeAmount
    received_date: date = Field(default_factory=today_in_lima)
    category_id: UUID
    account_id: UUID
    source: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("source", "notes")
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)


class Income(IncomeCreate):
    income_id: UUID
    is_voided: bool = False


class IncomeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: IncomeAmount | None = None
    received_date: date | None = None
    category_id: UUID | None = None
    account_id: UUID | None = None
    source: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("source", "notes")
    @classmethod
    def normalize_text(cls, value: str | None) -> str | None:
        return normalize_optional_text(value)

    @model_validator(mode="after")
    def valid_patch(self) -> "IncomeUpdate":
        if not self.model_fields_set:
            raise ValueError("Incluye al menos un campo para actualizar.")
        if any(getattr(self, key) is None for key in self.model_fields_set - {"source", "notes"}):
            raise ValueError("Importe, fecha, categoría y cuenta no admiten null.")
        return self


class IncomeFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    year: int = Field(ge=1900, le=9999)
    month: int = Field(ge=1, le=12)
    category_id: UUID | None = None
    account_id: UUID | None = None
    search: str = Field(default="", max_length=200)


class IncomePage(BaseModel):
    items: list[Income]
    total_count: int
    limit: int
    offset: int


class IncomeCategoryTotal(BaseModel):
    category_id: UUID
    category_name: str
    count: int
    total_amount: Decimal


class IncomeAccountTotal(BaseModel):
    account_id: UUID
    account_name: str
    count: int
    total_amount: Decimal


class IncomeDayTotal(BaseModel):
    received_date: date
    count: int
    total_amount: Decimal
    cumulative_amount: Decimal


class IncomeComparison(BaseModel):
    current_start: date
    current_end: date
    previous_start: date | None
    previous_end: date | None
    current_amount: Decimal
    previous_amount: Decimal | None
    difference_amount: Decimal | None
    percentage_change: Decimal | None


class IncomeMonthlySummary(BaseModel):
    year: int
    month: int
    count: int
    total_amount: Decimal
    categories: list[IncomeCategoryTotal]
    accounts: list[IncomeAccountTotal]
    days: list[IncomeDayTotal]
    comparison: IncomeComparison
