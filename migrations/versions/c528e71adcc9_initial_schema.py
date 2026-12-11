"""Compatibility revision for the original duplicate initial schema.

Revision ID: c528e71adcc9
Revises: 5531028b0ae6
Create Date: 2026-10-27 20:56:45.795287

"""
revision = 'c528e71adcc9'
down_revision = '5531028b0ae6'
branch_labels = None
depends_on = None


def upgrade():
    # Keep the second original revision ID for databases that already stamped it.
    pass


def downgrade():
    pass
