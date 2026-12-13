"""Persist the explicit recipient selection for each campaign."""
from alembic import op
import sqlalchemy as sa

revision = "0003_campaign_recipients"
down_revision = "0002_campaign_pacing"
branch_labels = None
depends_on = None

def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("campaigns")}
    if "selected_recipient_ids" not in cols:
        op.add_column("campaigns", sa.Column("selected_recipient_ids", sa.JSON(), nullable=True))

def downgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("campaigns")}
    if "selected_recipient_ids" in cols:
        op.drop_column("campaigns", "selected_recipient_ids")
