"""add_is_custom_price_to_order_items

Revision ID: c9e5f3a7b2d4
Revises: b8d4e2f6a1c3
Create Date: 2026-12-18 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c9e5f3a7b2d4'
down_revision: Union[str, Sequence[str], None] = 'b8d4e2f6a1c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 收銀台自訂單價的品項 (單據上以 * 標示為時價)；既有資料皆非自訂價
    op.add_column(
        'order_items',
        sa.Column('is_custom_price', sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column('order_items', 'is_custom_price')
