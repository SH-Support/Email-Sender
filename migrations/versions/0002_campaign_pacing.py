"""Add multi-sender and paced campaign delivery fields."""
from alembic import op
import sqlalchemy as sa

revision = "0002_campaign_pacing"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("campaigns", sa.Column("selected_account_ids", sa.JSON(), nullable=True))
    op.add_column("campaigns", sa.Column("target_count", sa.Integer(), nullable=True))
    op.add_column("campaigns", sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("deliveries", sa.Column("sender_account_id", sa.Integer(), nullable=True))
    op.add_column("deliveries", sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_deliveries_sender_account_id_email_accounts", "deliveries", "email_accounts", ["sender_account_id"], ["id"])

def downgrade() -> None:
    op.drop_constraint("fk_deliveries_sender_account_id_email_accounts", "deliveries", type_="foreignkey")
    op.drop_column("deliveries", "scheduled_for")
    op.drop_column("deliveries", "sender_account_id")
    op.drop_column("campaigns", "duration_seconds")
    op.drop_column("campaigns", "target_count")
    op.drop_column("campaigns", "selected_account_ids")
