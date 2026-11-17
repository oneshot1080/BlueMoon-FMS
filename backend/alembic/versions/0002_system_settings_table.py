"""Add CAU_HINH_HE_THONG table for editable building/branding/SMTP/template settings."""

from alembic import op
import sqlalchemy as sa

revision = "0002_system_settings_table"
down_revision = "0001_initial_19_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "CAU_HINH_HE_THONG",
        sa.Column("key", sa.String(80), primary_key=True),
        sa.Column("value", sa.String(500), nullable=False),
        sa.Column("description", sa.String(255), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )


def downgrade() -> None:
    op.drop_table("CAU_HINH_HE_THONG")
