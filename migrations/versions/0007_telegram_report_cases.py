"""Create Telegram report evidence cases; no automated report submission."""
from alembic import op
import sqlalchemy as sa

revision = "0007_telegram_report_cases"
down_revision = "0006_template_visibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "telegram_report_cases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reporter_telegram_id", sa.BigInteger(), nullable=False, index=True),
        sa.Column("target", sa.String(length=255), nullable=False),
        sa.Column("violation_type", sa.String(length=300), nullable=False),
        sa.Column("occurrence_count", sa.Integer(), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_telegram_report_cases_reporter_telegram_id", "telegram_report_cases", ["reporter_telegram_id"])\n    op.create_index("ix_telegram_report_cases_created_at", "telegram_report_cases", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_telegram_report_cases_created_at", table_name="telegram_report_cases")\n    op.drop_index("ix_telegram_report_cases_reporter_telegram_id", table_name="telegram_report_cases")
    op.drop_table("telegram_report_cases")
