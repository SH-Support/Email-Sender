"""Add template ownership and public/private visibility."""
from alembic import op
import sqlalchemy as sa

revision = "0006_template_visibility"
down_revision = "0005_bot_texts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Names were globally unique in the original schema; ownership now scopes names.
    op.execute("ALTER TABLE email_templates DROP CONSTRAINT IF EXISTS email_templates_name_key")
    op.add_column("email_templates", sa.Column("owner_telegram_id", sa.BigInteger(), nullable=True))
    op.add_column("email_templates", sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("email_templates", sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_email_templates_name", "email_templates", ["name"])\n    op.create_index("ix_email_templates_owner_telegram_id", "email_templates", ["owner_telegram_id"])
    op.create_index("ix_email_templates_is_public", "email_templates", ["is_public"])
    # Preserve templates already present as shared, built-in templates.
    op.execute("UPDATE email_templates SET is_public = TRUE, is_system = TRUE WHERE owner_telegram_id IS NULL")


def downgrade() -> None:
    op.drop_index("ix_email_templates_is_public", table_name="email_templates")
    op.drop_index("ix_email_templates_owner_telegram_id", table_name="email_templates")\n    op.drop_index("ix_email_templates_name", table_name="email_templates")
    op.drop_column("email_templates", "is_system")
    op.drop_column("email_templates", "is_public")
    op.drop_column("email_templates", "owner_telegram_id")
    op.create_unique_constraint("email_templates_name_key", "email_templates", ["name"])
