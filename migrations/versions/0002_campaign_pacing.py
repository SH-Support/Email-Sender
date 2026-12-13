"""Add multi-sender and paced campaign delivery fields."""
from alembic import op
import sqlalchemy as sa

revision = "0002_campaign_pacing"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    campaign_cols = {c["name"] for c in inspector.get_columns("campaigns")}
    delivery_cols = {c["name"] for c in inspector.get_columns("deliveries")}
    if "selected_account_ids" not in campaign_cols:
        op.add_column("campaigns", sa.Column("selected_account_ids", sa.JSON(), nullable=True))
    if "target_count" not in campaign_cols:
        op.add_column("campaigns", sa.Column("target_count", sa.Integer(), nullable=True))
    if "duration_seconds" not in campaign_cols:
        op.add_column("campaigns", sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="0"))
    if "sender_account_id" not in delivery_cols:
        op.add_column("deliveries", sa.Column("sender_account_id", sa.Integer(), nullable=True))
    if "scheduled_for" not in delivery_cols:
        op.add_column("deliveries", sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=True))
    sender_fk_exists = any("sender_account_id" in (fk.get("constrained_columns") or [])
        for fk in inspector.get_foreign_keys("deliveries"))
    if not sender_fk_exists:
        op.create_foreign_key("fk_deliveries_sender_account_id_email_accounts", "deliveries", "email_accounts", ["sender_account_id"], ["id"])

def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    fk_names = {fk.get("name") for fk in inspector.get_foreign_keys("deliveries")}
    if "fk_deliveries_sender_account_id_email_accounts" in fk_names:
        op.drop_constraint("fk_deliveries_sender_account_id_email_accounts", "deliveries", type_="foreignkey")
    delivery_cols = {c["name"] for c in inspector.get_columns("deliveries")}
    campaign_cols = {c["name"] for c in inspector.get_columns("campaigns")}
    for col in ("scheduled_for", "sender_account_id"):
        if col in delivery_cols:
            op.drop_column("deliveries", col)
    for col in ("duration_seconds", "target_count", "selected_account_ids"):
        if col in campaign_cols:
            op.drop_column("campaigns", col)
