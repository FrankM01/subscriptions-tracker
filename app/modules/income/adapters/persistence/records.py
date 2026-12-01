"""Income-only storage: exact cents and restrictive catalog references."""

from datetime import date

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Integer, String, Text, UniqueConstraint, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.infrastructure.database import Base


class IncomeAccountRecord(Base):
    __tablename__ = "income_accounts"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_income_accounts_name"),
        UniqueConstraint("name", name="uq_income_accounts_name"),
    )
    account_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)


class IncomeCategoryRecord(Base):
    __tablename__ = "income_categories"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="ck_income_categories_name"),
        CheckConstraint("length(trim(name_key)) > 0", name="ck_income_categories_key"),
        UniqueConstraint("name_key", name="uq_income_categories_key"),
    )
    category_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    name_key: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())


class IncomeRecord(Base):
    __tablename__ = "incomes"
    __table_args__ = (
        CheckConstraint("amount_cents BETWEEN 1 AND 999999999", name="ck_incomes_amount"),
        CheckConstraint("received_date >= '1900-01-01'", name="ck_incomes_date"),
        CheckConstraint("source IS NULL OR length(source) <= 200", name="ck_incomes_source_length"),
        CheckConstraint("notes IS NULL OR length(notes) <= 2000", name="ck_incomes_notes_length"),
    )
    income_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    received_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    category_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("income_categories.category_id", ondelete="RESTRICT"), nullable=False, index=True,
    )
    account_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("income_accounts.account_id", ondelete="RESTRICT"), nullable=False, index=True,
    )
    source: Mapped[str | None] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text)
    is_voided: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
