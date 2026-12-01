"""Transitional persistence import; business operations live in UtilityService."""

from app.modules.utilities.adapters.persistence.store import SqlAlchemyUtilityStore as UtilityRepository
from app.modules.utilities.domain.errors import UtilityNotFoundError, UtilityEntryConflictError

__all__ = ["UtilityRepository", "UtilityNotFoundError", "UtilityEntryConflictError"]
