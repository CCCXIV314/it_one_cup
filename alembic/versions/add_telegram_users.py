"""Add telegram_users table

Revision ID: add_telegram_users
Revises: initial
Create Date: 2025-10-26

"""
from alembic import op
import sqlalchemy as sa

revision = 'add_telegram_users'
down_revision = 'initial'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('telegram_users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('telegram_id', sa.String(), nullable=False),
        sa.Column('username', sa.String(), nullable=True),
        sa.Column('first_name', sa.String(), nullable=True),
        sa.Column('last_name', sa.String(), nullable=True),
        sa.Column('is_active', sa.Boolean(), default=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.Column('last_seen_at', sa.DateTime(timezone=True), default=sa.text('now()'), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    # Создаем индексы
    op.create_index('ix_telegram_users_telegram_id', 'telegram_users', ['telegram_id'], unique=True)
    op.create_index('ix_telegram_users_id', 'telegram_users', ['id'])

def downgrade():
    op.drop_index('ix_telegram_users_telegram_id', 'telegram_users')
    op.drop_index('ix_telegram_users_id', 'telegram_users')
    op.drop_table('telegram_users')