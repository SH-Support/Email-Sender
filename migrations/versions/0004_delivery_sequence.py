"""Allow multiple scheduled deliveries to the same recipient in one campaign."""
from alembic import op
import sqlalchemy as sa

revision = "0004_delivery_sequence"
down_revision = "0003_campaign_recipients"
branch_labels = None
depends_on = None

def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    cols = {c["name"] for c in inspector.get_columns("deliveries")}
    if "sequence_no" not in cols:
        op.add_column("deliveries", sa.Column("sequence_no", sa.Integer(), nullable=True))
    # Preserve existing deliveries with a stable sequence within each campaign.
    bind.execute(sa.text("""
        UPDATE deliveries AS d
        SET sequence_no = ranked.rn
        FROM (
            SELECT id, ROW_NUMBER() OVER (PARTITION BY campaign_id ORDER BY id) AS rn
            FROM deliveries
        ) AS ranked
        WHERE d.id = ranked.id AND d.sequence_no IS NULL
    """))
    op.alter_column("deliveries", "sequence_no", nullable=False, server_default="1")
    constraints = {c.get("name") for c in sa.inspect(bind).get_unique_constraints("deliveries")}
    if "uq_campaign_recipient" in constraints:
        op.drop_constraint("uq_campaign_recipient", "deliveries", type_="unique")
    if "uq_campaign_delivery_sequence" not in constraints:
        op.create_unique_constraint("uq_campaign_delivery_sequence", "deliveries", ["campaign_id", "sequence_no"])

def downgrade() -> None:
    bind = op.get_bind()
    constraints = {c.get("name") for c in sa.inspect(bind).get_unique_constraints("deliveries")}
    if "uq_campaign_delivery_sequence" in constraints:
        op.drop_constraint("uq_campaign_delivery_sequence", "deliveries", type_="unique")
    if "uq_campaign_recipient" not in constraints:
        op.create_unique_constraint("uq_campaign_recipient", "deliveries", ["campaign_id", "recipient_id"])
    cols = {c["name"] for c in sa.inspect(bind).get_columns("deliveries")}
    if "sequence_no" in cols:
        op.drop_column("deliveries", "sequence_no")
