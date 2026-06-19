"""add audit columns to department actions

Revision ID: 002_add_audit_columns_to_department_actions
Revises: 001_seed_department_actions
Create Date: 2026-06-18 14:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '002_add_audit_columns_to_department_actions'
down_revision = '001_seed_department_actions'
branch_labels = None
depends_on = None

def upgrade():
    op.add_column('department_actions', sa.Column('version', sa.Integer(), server_default='1', nullable=False))
    op.add_column('department_actions', sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.add_column('department_actions', sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    # Note: In a production PostgreSQL environment, you would typically create a trigger 
    # to handle the automatic update of the 'updated_at' column on every row modification.

def downgrade():
    op.drop_column('department_actions', 'updated_at')
    op.drop_column('department_actions', 'created_at')
    op.drop_column('department_actions', 'version')