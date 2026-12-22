"""Durable ingestion jobs."""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

DDL = {
    "postgresql": [
        """CREATE TABLE jobs (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36), 
	name VARCHAR NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	payload BYTEA, 
	status VARCHAR NOT NULL, 
	attempts INTEGER NOT NULL, 
	available FLOAT NOT NULL, 
	created INTEGER, 
	source_id VARCHAR(36), 
	error VARCHAR, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, digest), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(source_id) REFERENCES sources (id)
)""",
        """CREATE INDEX ix_jobs_available ON jobs (available)""",
        """CREATE INDEX ix_jobs_user_id ON jobs (user_id)""",
    ],
    "sqlite": [
        """CREATE TABLE jobs (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36), 
	name VARCHAR NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	payload BLOB, 
	status VARCHAR NOT NULL, 
	attempts INTEGER NOT NULL, 
	available FLOAT NOT NULL, 
	created INTEGER, 
	source_id VARCHAR(36), 
	error VARCHAR, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, digest), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(source_id) REFERENCES sources (id)
)""",
        """CREATE INDEX ix_jobs_available ON jobs (available)""",
        """CREATE INDEX ix_jobs_user_id ON jobs (user_id)""",
    ],
}


def upgrade():
    for statement in DDL[op.get_bind().dialect.name]:
        op.execute(statement)


def downgrade():
    op.drop_table("jobs")
