"""Initial revision

Revision ID: initial
Revises: 
Create Date: 2025-10-19

"""
from alembic import op
import sqlalchemy as sa

revision = 'initial'
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('transactions',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('correlation_id', sa.String(), nullable=True),
        sa.Column('payload', sa.JSON(), nullable=True),
        sa.Column('status', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    # Add other tables similarly
    op.create_table('rules',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('type', sa.String(), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=True),
        sa.Column('priority', sa.Integer(), nullable=True),
        sa.Column('config', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    # ... other tables: rules_history, notifications, metrics, outbox

def downgrade():
    op.drop_table('transactions')
    # Drop others