"""Utility use cases coordinate pure payment rules and atomic persistence."""

from collections.abc import Callable
from datetime import date
from uuid import uuid4

from app.modules.utilities.application.ports import UtilitySession, UtilityStore
from app.modules.utilities.domain.errors import UtilityEntryConflictError, UtilityNotFoundError
from app.modules.utilities.domain.models import (
    Utility, UtilityCreate, UtilityEntry, UtilityEntryCreate, UtilityEntryUpdate,
    UtilityMonthlySummary, UtilityPaymentConfirmation, UtilityUpdate,
)
from app.modules.utilities.domain import payments
from app.shared.domain.dates import today_in_lima


class UtilityService:
    def __init__(self, repository: UtilityStore, clock: Callable[[], date] = today_in_lima) -> None:
        self._repository = repository
        self._clock = clock

    def create(self, data: UtilityCreate) -> Utility:
        utility = Utility(utility_id=uuid4(), **data.model_dump())
        with self._repository.transaction() as unit:
            unit.add(utility)
        return utility

    def get(self, utility_id: str) -> Utility:
        utility = self._repository.get(utility_id)
        if utility is None:
            raise UtilityNotFoundError("Servicio no encontrado.")
        return utility

    def list_all(self, is_active: bool | None = None) -> list[Utility]:
        return self._repository.list_all(is_active)

    def get_monthly_summary(self, year: int, month: int) -> UtilityMonthlySummary:
        return self._repository.get_monthly_summary(year, month)

    def update(self, utility_id: str, data: UtilityUpdate) -> Utility:
        with self._repository.transaction(utility_id) as unit:
            result = payments.update_utility(unit.load(utility_id), data)
            unit.save(result)
        return result

    def list_entries(self, utility_id: str) -> list[UtilityEntry]:
        self.get(utility_id)
        return self._repository.list_entries(utility_id)

    @staticmethod
    def _require_unique_period(unit: UtilitySession, entry: UtilityEntry, exclude_id: str | None = None) -> None:
        if unit.period_exists(str(entry.utility_id), entry.year, entry.month, exclude_id):
            raise UtilityEntryConflictError("Ya existe un registro para ese servicio y período.")

    def create_entry(self, utility_id: str, data: UtilityEntryCreate) -> UtilityEntry:
        with self._repository.transaction(utility_id) as unit:
            result = payments.create_entry(unit.load(utility_id), data, self._clock())
            self._require_unique_period(unit, result)
            unit.add_entry(result)
        return result

    def update_entry(self, utility_id: str, entry_id: str, data: UtilityEntryUpdate) -> UtilityEntry:
        with self._repository.transaction(utility_id) as unit:
            result = payments.correct_entry(unit.load_entry(utility_id, entry_id), data, self._clock())
            self._require_unique_period(unit, result, entry_id)
            unit.save_entry(result)
        return result

    def confirm_payment(self, utility_id: str, entry_id: str, data: UtilityPaymentConfirmation) -> UtilityEntry:
        with self._repository.transaction(utility_id) as unit:
            result = payments.confirm(unit.load_entry(utility_id, entry_id), data, self._clock())
            unit.save_entry(result)
        return result

    def undo_payment(self, utility_id: str, entry_id: str) -> UtilityEntry:
        with self._repository.transaction(utility_id) as unit:
            result = payments.undo(unit.load_entry(utility_id, entry_id))
            unit.save_entry(result)
        return result
