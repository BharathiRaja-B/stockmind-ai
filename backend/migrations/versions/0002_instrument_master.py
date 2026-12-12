"""Add instrument-master metadata to existing stocks table.

Revision ID: 0002_instrument_master
Revises: 0001_phase13
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_instrument_master"
down_revision = "0001_phase13"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("stocks", sa.Column("isin", sa.String(12), nullable=True))
    op.add_column("stocks", sa.Column("sector", sa.String(120), nullable=True))
    op.add_column("stocks", sa.Column("industry", sa.String(160), nullable=True))
    op.add_column("stocks", sa.Column("security_type", sa.String(32), nullable=False, server_default="EQUITY"))
    op.add_column("stocks", sa.Column("listing_status", sa.String(24), nullable=False, server_default="UNKNOWN"))
    op.create_index("ix_stocks_isin", "stocks", ["isin"])
    op.create_index("ix_stocks_sector", "stocks", ["sector"])
    op.create_index("ix_stocks_listing_status", "stocks", ["listing_status"])

def downgrade() -> None:
    op.drop_index("ix_stocks_listing_status", table_name="stocks")
    op.drop_index("ix_stocks_sector", table_name="stocks")
    op.drop_index("ix_stocks_isin", table_name="stocks")
    op.drop_column("stocks", "listing_status")
    op.drop_column("stocks", "security_type")
    op.drop_column("stocks", "industry")
    op.drop_column("stocks", "sector")
    op.drop_column("stocks", "isin")
