"""Add editable Telegram bot texts."""
from alembic import op
import sqlalchemy as sa

revision = "0005_bot_texts"
down_revision = "0004_delivery_sequence"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table(
        "bot_texts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("key", sa.String(length=80), nullable=False, unique=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

def downgrade() -> None:
    op.drop_table("bot_texts")
