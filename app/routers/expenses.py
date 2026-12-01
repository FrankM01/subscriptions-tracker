"""Transitional router imports, preserving dependency identity until A12."""

from app.modules.expenses.adapters.http.router import (
    router, categories_router, ERRORS, get_service, get_filters, list_categories, create_category,
    update_category, create_subcategory, update_subcategory, create_expense, list_expenses,
    get_summary, get_expense, update_expense, void_expense, restore_expense,
)

__all__ = [
    "router", "categories_router", "ERRORS", "get_service", "get_filters", "list_categories",
    "create_category", "update_category", "create_subcategory", "update_subcategory",
    "create_expense", "list_expenses", "get_summary", "get_expense", "update_expense",
    "void_expense", "restore_expense",
]
