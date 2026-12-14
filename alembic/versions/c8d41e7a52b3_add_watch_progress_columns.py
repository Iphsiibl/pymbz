"""add watch progress columns to student_video_progress

Revision ID: c8d41e7a52b3
Revises: 5fc63960a301
Create Date: 2026-12-14 16:30:00.000000

组长批准（2026-12-14）：假视频占位联调需要记录观看进度。
- last_position_seconds：播放器当前播放位置（秒），可空（历史数据无观看行为）；
- total_watch_seconds：累计观看秒数（去重累加），历史行回填 0；
- last_watched_at：最近一次上报时间（中国本地时间 naive，与 student 表同口径）。

写入方是 POST /api/v1/me/videos/{video_id}/progress（platform 上下文）；
学情分析 / 章节考试 / 我的课程都读这张表，写入即三方联动。
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c8d41e7a52b3'
down_revision: Union[str, Sequence[str], None] = '5fc63960a301'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # SQLite 需要 batch 模式做 ALTER TABLE
    with op.batch_alter_table('student_video_progress', schema=None) as batch_op:
        batch_op.add_column(sa.Column('last_position_seconds', sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column('total_watch_seconds', sa.Integer(), nullable=False, server_default='0')
        )
        batch_op.add_column(sa.Column('last_watched_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('student_video_progress', schema=None) as batch_op:
        batch_op.drop_column('last_watched_at')
        batch_op.drop_column('total_watch_seconds')
        batch_op.drop_column('last_position_seconds')
