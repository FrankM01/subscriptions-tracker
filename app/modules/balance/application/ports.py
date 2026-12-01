from datetime import date
from typing import Protocol


class BalanceStore(Protocol):
    def totals(self, start: date, end: date) -> dict[str, int]: ...
