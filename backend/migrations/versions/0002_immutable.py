"""Protect published versions, including direct SQL updates."""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""CREATE FUNCTION protect_version() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'Published versions are immutable'; END; $$""")
        op.execute("""CREATE TRIGGER immutable_version BEFORE UPDATE OR DELETE ON versions
            FOR EACH ROW EXECUTE FUNCTION protect_version()""")
    else:
        for action in ("UPDATE", "DELETE"):
            op.execute(f"""CREATE TRIGGER immutable_version_{action} BEFORE {action} ON versions
                BEGIN SELECT RAISE(ABORT, 'Published versions are immutable'); END""")


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER immutable_version ON versions")
        op.execute("DROP FUNCTION protect_version()")
    else:
        for action in ("UPDATE", "DELETE"):
            op.execute(f"DROP TRIGGER immutable_version_{action}")
