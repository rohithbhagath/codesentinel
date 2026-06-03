"""add_user_role

Revision ID: 9aa6a0220fa4
Revises: a81b37df2194
Create Date: 2026-06-03 01:29:04.481259

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9aa6a0220fa4'
down_revision: Union[str, None] = 'a81b37df2194'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('role', sa.String(length=50), nullable=False, server_default='developer'))
    op.add_column('review_jobs', sa.Column('summary', sa.String(length=65535), nullable=True))
    op.add_column('review_jobs', sa.Column('verdict', sa.String(length=50), nullable=True))


def downgrade() -> None:
    op.drop_column('review_jobs', 'verdict')
    op.drop_column('review_jobs', 'summary')
    op.drop_column('users', 'role')
