"""Initial contracts for personal utility contributions (all amounts in PEN)."""

from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from app.shared.domain.dates import today_in_lima


PersonalAmount = Annotated[Decimal, Field(gt=0, decimal_places=2, max_digits=9)]


class UtilityCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    provider: str | None = None

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("El nombre del servicio no puede estar vacío.")
        return value

    @field_validator("provider")
    @classmethod
    def normalize_provider(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class Utility(UtilityCreate):
    utility_id: UUID
    is_active: bool = True


class UtilityUpdate(BaseModel):
    """Partial catalog update; explicit null clears only the provider."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    provider: str | None = None
    is_active: bool | None = Field(default=None, strict=True)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return UtilityCreate.name_must_not_be_blank(value) if value is not None else None

    @field_validator("provider")
    @classmethod
    def normalize_provider(cls, value: str | None) -> str | None:
        return UtilityCreate.normalize_provider(value)

    @model_validator(mode="after")
    def validate_update(self) -> "UtilityUpdate":
        if not self.model_fields_set:
            raise ValueError("Incluye al menos un campo para actualizar.")
        for field in ("name", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} no puede ser null.")
        return self


class UtilityEntryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    year: int = Field(ge=1900, le=9999)
    month: int = Field(ge=1, le=12)
    amount: PersonalAmount
    due_date: date | None = None
    paid_date: date | None = None
    notes: str | None = None

    @field_validator("paid_date")
    @classmethod
    def payment_must_not_be_future(cls, value: date | None) -> date | None:
        if value is not None and value > today_in_lima():
            raise ValueError("La fecha de pago no puede estar en el futuro.")
        return value


class UtilityEntry(UtilityEntryCreate):
    entry_id: UUID
    utility_id: UUID

    @computed_field
    @property
    def status(self) -> str:
        return "paid" if self.paid_date is not None else "pending"


class UtilityEntryUpdate(BaseModel):
    """Corrections preserve payment state; use confirm/undo to change it."""

    model_config = ConfigDict(extra="forbid")

    year: int | None = Field(default=None, ge=1900, le=9999)
    month: int | None = Field(default=None, ge=1, le=12)
    amount: PersonalAmount | None = None
    due_date: date | None = None
    paid_date: date | None = None
    notes: str | None = None

    @field_validator("paid_date")
    @classmethod
    def validate_paid_date(cls, value: date | None) -> date | None:
        return UtilityEntryCreate.payment_must_not_be_future(value)

    @model_validator(mode="after")
    def validate_update(self) -> "UtilityEntryUpdate":
        if not self.model_fields_set:
            raise ValueError("Incluye al menos un campo para actualizar.")
        for field in ("year", "month", "amount", "paid_date"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} no puede ser null.")
        return self


class UtilityPaymentConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paid_date: date | None = None
    amount: PersonalAmount | None = None

    @field_validator("paid_date")
    @classmethod
    def validate_paid_date(cls, value: date | None) -> date | None:
        return UtilityEntryCreate.payment_must_not_be_future(value)


class UtilityMonthlySummary(BaseModel):
    """Totals by service period, including archived services, in PEN."""

    year: int
    month: int
    pending_count: int
    paid_count: int
    total_pending: Decimal
    total_paid: Decimal
