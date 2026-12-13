"""Retain the migration graph after removing Telegram Reporter.

The feature and its model were removed, but existing databases may already
record this revision in alembic_version. Keep this revision as a no-op so
Alembic can resolve both databases at 0006 and databases already at 0007.
"""
revision = "0007_telegram_report_cases"
down_revision = "0006_template_visibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
