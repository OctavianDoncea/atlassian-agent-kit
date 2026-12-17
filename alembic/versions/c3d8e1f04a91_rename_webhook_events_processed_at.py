"""rename webhook_events.proceessed_at to processed_at

Revision ID: c3d8e1f04a91
Revises: b2a821d53c67
Create Date: 2026-12-18 00:58:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = 'c3d8e1f04a91'
down_revision: Union[str, Sequence[str], None] = 'b2a821d53c67'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column('webhook_events', 'proceessed_at', new_column_name='processed_at')


def downgrade() -> None:
    op.alter_column('webhook_events', 'processed_at', new_column_name='proceessed_at')
