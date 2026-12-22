"""Private chat turns, cleared separately from memories."""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

DDL = [
    "CREATE TABLE conversations (id VARCHAR(36) PRIMARY KEY NOT NULL, user_id VARCHAR(36) NOT NULL REFERENCES users(id), created_at VARCHAR NOT NULL, turn JSON NOT NULL)",
    "CREATE INDEX ix_conversations_user_id ON conversations(user_id)",
]


def upgrade():
    for statement in DDL:
        op.execute(statement)


def downgrade():
    op.drop_table("conversations")
