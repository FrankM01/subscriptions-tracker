"""Create received income, initial accounts and editable categories.

Revision ID: e72b630d91af
Revises: c48d19a20f65
"""

from uuid import NAMESPACE_URL, uuid5

from alembic import op
import sqlalchemy as sa

revision = "e72b630d91af"
down_revision = "c48d19a20f65"
branch_labels = None
depends_on = None


def upgrade() -> None:
    accounts = op.create_table(
        "income_accounts",
        sa.Column("account_id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_income_accounts_name"),
        sa.UniqueConstraint("name", name="uq_income_accounts_name"),
    )
    categories = op.create_table(
        "income_categories",
        sa.Column("category_id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("name_key", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_income_categories_name"),
        sa.CheckConstraint("length(trim(name_key)) > 0", name="ck_income_categories_key"),
        sa.UniqueConstraint("name_key", name="uq_income_categories_key"),
    )
    op.create_table(
        "incomes",
        sa.Column("income_id", sa.String(36), primary_key=True),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("received_date", sa.Date(), nullable=False),
        sa.Column("category_id", sa.String(36), nullable=False),
        sa.Column("account_id", sa.String(36), nullable=False),
        sa.Column("source", sa.String(200)),
        sa.Column("notes", sa.Text()),
        sa.Column("is_voided", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["category_id"], ["income_categories.category_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["account_id"], ["income_accounts.account_id"], ondelete="RESTRICT"),
        sa.CheckConstraint("amount_cents BETWEEN 1 AND 999999999", name="ck_incomes_amount"),
        sa.CheckConstraint("received_date >= '1900-01-01'", name="ck_incomes_date"),
        sa.CheckConstraint("source IS NULL OR length(source) <= 200", name="ck_incomes_source_length"),
        sa.CheckConstraint("notes IS NULL OR length(notes) <= 2000", name="ck_incomes_notes_length"),
    )
    for field in ("received_date", "category_id", "account_id"):
        op.create_index("ix_incomes_" + field, "incomes", [field])
    # Frozen seed values and namespaces; never import application catalog data here.
    op.bulk_insert(accounts, [{
        "account_id": str(uuid5(NAMESPACE_URL, "control-budget:income:account:" + name.casefold())),
        "name": name,
    } for name in ("Efectivo", "BCP")])
    op.bulk_insert(categories, [{
        "category_id": str(uuid5(NAMESPACE_URL, "control-budget:income:category:" + name.casefold())),
        "name": name, "name_key": name.casefold(),
    } for name in ("Sueldo", "Trabajos independientes", "Bonos y gratificaciones", "Otros ingresos")])


def downgrade() -> None:
    for field in ("account_id", "category_id", "received_date"):
        op.drop_index("ix_incomes_" + field, table_name="incomes")
    op.drop_table("incomes")
    op.drop_table("income_categories")
    op.drop_table("income_accounts")
