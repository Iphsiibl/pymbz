"""add practice generation state columns

Revision ID: e26a8c3f1d90
Revises: d25a7c1e9b40
Create Date: 2026-12-19 17:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e26a8c3f1d90'
down_revision: Union[str, Sequence[str], None] = 'd25a7c1e9b40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('practice_session', schema=None) as batch_op:
        batch_op.add_column(sa.Column('generation_state', sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column('generation_error', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('generation_warnings', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('practice_session', schema=None) as batch_op:
        batch_op.drop_column('generation_warnings')
        batch_op.drop_column('generation_error')
        batch_op.drop_column('generation_state')
