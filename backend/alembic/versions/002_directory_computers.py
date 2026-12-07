"""Active Directory computer mirror

Adds directory_computers, filled by the Active Directory integration's sync. 001 builds tables from the current
models, so on a fresh database the table already exists and this revision only records the version.

Revision ID: 002
Revises: 001
Create Date: 2026-11-05
"""
from alembic import op
import sqlalchemy as sa

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("directory_computers"):
        return
    op.create_table(
        "directory_computers",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("integration_id", sa.Integer, sa.ForeignKey("integrations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("object_guid", sa.String(36), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("dns_hostname", sa.String(255)),
        sa.Column("distinguished_name", sa.String(500)),
        sa.Column("ou", sa.String(500)),
        sa.Column("operating_system", sa.String(100)),
        sa.Column("os_version", sa.String(50)),
        sa.Column("enabled", sa.Boolean),
        sa.Column("last_logon", sa.DateTime),
        sa.Column("when_created", sa.DateTime),
        sa.Column("description", sa.String(255)),
        sa.Column("endpoint_id", sa.Integer, sa.ForeignKey("endpoints.id", ondelete="SET NULL")),
        sa.Column("first_seen", sa.DateTime),
        sa.Column("last_seen", sa.DateTime),
        sa.UniqueConstraint("integration_id", "object_guid", name="uq_directory_computer_guid"),
    )
    op.create_index("ix_directory_computers_integration_id", "directory_computers", ["integration_id"])
    op.create_index("ix_directory_computers_name", "directory_computers", ["name"])
    op.create_index("ix_directory_computers_endpoint_id", "directory_computers", ["endpoint_id"])


def downgrade() -> None:
    op.drop_table("directory_computers")
