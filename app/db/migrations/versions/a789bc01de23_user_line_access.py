"""Optional per-user subscription and runtime line scopes. No user backfill."""
from alembic import op
import sqlalchemy as sa

revision = "a789bc01de23"
down_revision = "f678ab90cd12"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "user_line_access",
        sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_created_at", sa.DateTime, nullable=False),
        sa.Column("mode", sa.String(12), nullable=False),
        sa.Column("line_ids", sa.JSON, nullable=False),
        sa.Column("revision", sa.String(36), nullable=False),
        sa.Column("updated_by", sa.String(34), nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.CheckConstraint("mode IN ('default', 'selected')", name="ck_line_access_mode"),
    )


def downgrade():
    table = sa.table("user_line_access", sa.column("mode"))
    if op.get_bind().execute(sa.select(table.c.mode).where(table.c.mode != "default").limit(1)).first():
        raise RuntimeError("Restricted user lines exist; refusing to restore public access")
    op.drop_table("user_line_access")
