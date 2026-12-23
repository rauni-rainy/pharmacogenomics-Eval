"""Immutable, versioned public research data. No session or sample columns."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "b824e7db6311"
down_revision = "330d960a2081"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "evidence_releases",
        sa.Column("release", sa.String(100), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("payload", JSONB, nullable=False),
        sa.Column("loaded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table("evidence_releases")
