"""Initial Cortex schema. Frozen DDL for each supported dialect."""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

DDL = {
    "postgresql": [
        """CREATE TABLE users (
	id VARCHAR(36) NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email)
)""",
        """CREATE TABLE audit_logs (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	action VARCHAR NOT NULL, 
	target VARCHAR NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)""",
        """CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at)""",
        """CREATE INDEX ix_audit_logs_user_id ON audit_logs (user_id)""",
        """CREATE TABLE projects (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	description VARCHAR(4000) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)""",
        """CREATE INDEX ix_projects_user_id ON projects (user_id)""",
        """CREATE TABLE sessions (
	token_hash VARCHAR(64) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (token_hash), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)""",
        """CREATE INDEX ix_sessions_expires_at ON sessions (expires_at)""",
        """CREATE INDEX ix_sessions_user_id ON sessions (user_id)""",
        """CREATE TABLE integrations (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	name VARCHAR NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	key_hash VARCHAR(64) NOT NULL, 
	read BOOLEAN NOT NULL, 
	write BOOLEAN NOT NULL, 
	revoked BOOLEAN NOT NULL, 
	last_access VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	UNIQUE (key_hash)
)""",
        """CREATE INDEX ix_integrations_user_id ON integrations (user_id)""",
        """CREATE TABLE sources (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36), 
	name VARCHAR NOT NULL, 
	kind VARCHAR NOT NULL, 
	content VARCHAR NOT NULL, 
	original BYTEA NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	created_at VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, digest), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
)""",
        """CREATE INDEX ix_sources_user_id ON sources (user_id)""",
        """CREATE TABLE memories (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36), 
	source_id VARCHAR(36) NOT NULL, 
	version INTEGER NOT NULL, 
	current JSON NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(source_id) REFERENCES sources (id)
)""",
        """CREATE INDEX ix_memories_project_id ON memories (project_id)""",
        """CREATE INDEX ix_memories_user_id ON memories (user_id)""",
        """CREATE TABLE memory_approvals (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	integration_id VARCHAR(36) NOT NULL, 
	idempotency_key VARCHAR(128) NOT NULL, 
	memory_id VARCHAR(36), 
	expected_version INTEGER, 
	content VARCHAR NOT NULL, 
	status VARCHAR NOT NULL, 
	created_at VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (integration_id, idempotency_key), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(integration_id) REFERENCES integrations (id), 
	FOREIGN KEY(memory_id) REFERENCES memories (id)
)""",
        """CREATE INDEX ix_memory_approvals_user_id ON memory_approvals (user_id)""",
        """CREATE TABLE memory_versions (
	memory_id VARCHAR(36) NOT NULL, 
	version INTEGER NOT NULL, 
	snapshot JSON NOT NULL, 
	PRIMARY KEY (memory_id, version), 
	FOREIGN KEY(memory_id) REFERENCES memories (id) ON DELETE CASCADE
)""",
    ],
    "sqlite": [
        """CREATE TABLE users (
	id VARCHAR(36) NOT NULL, 
	email VARCHAR(254) NOT NULL, 
	password_hash VARCHAR(255) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email)
)""",
        """CREATE TABLE audit_logs (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	action VARCHAR NOT NULL, 
	target VARCHAR NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)""",
        """CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at)""",
        """CREATE INDEX ix_audit_logs_user_id ON audit_logs (user_id)""",
        """CREATE TABLE projects (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	name VARCHAR(120) NOT NULL, 
	description VARCHAR(4000) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)""",
        """CREATE INDEX ix_projects_user_id ON projects (user_id)""",
        """CREATE TABLE sessions (
	token_hash VARCHAR(64) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	expires_at DATETIME NOT NULL, 
	PRIMARY KEY (token_hash), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
)""",
        """CREATE INDEX ix_sessions_expires_at ON sessions (expires_at)""",
        """CREATE INDEX ix_sessions_user_id ON sessions (user_id)""",
        """CREATE TABLE integrations (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	name VARCHAR NOT NULL, 
	project_id VARCHAR(36) NOT NULL, 
	key_hash VARCHAR(64) NOT NULL, 
	read BOOLEAN NOT NULL, 
	write BOOLEAN NOT NULL, 
	revoked BOOLEAN NOT NULL, 
	last_access VARCHAR, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	UNIQUE (key_hash)
)""",
        """CREATE INDEX ix_integrations_user_id ON integrations (user_id)""",
        """CREATE TABLE sources (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36), 
	name VARCHAR NOT NULL, 
	kind VARCHAR NOT NULL, 
	content VARCHAR NOT NULL, 
	original BLOB NOT NULL, 
	digest VARCHAR(64) NOT NULL, 
	created_at VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, digest), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id)
)""",
        """CREATE INDEX ix_sources_user_id ON sources (user_id)""",
        """CREATE TABLE memories (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	project_id VARCHAR(36), 
	source_id VARCHAR(36) NOT NULL, 
	version INTEGER NOT NULL, 
	current JSON NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(project_id) REFERENCES projects (id), 
	FOREIGN KEY(source_id) REFERENCES sources (id)
)""",
        """CREATE INDEX ix_memories_project_id ON memories (project_id)""",
        """CREATE INDEX ix_memories_user_id ON memories (user_id)""",
        """CREATE TABLE memory_approvals (
	id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	integration_id VARCHAR(36) NOT NULL, 
	idempotency_key VARCHAR(128) NOT NULL, 
	memory_id VARCHAR(36), 
	expected_version INTEGER, 
	content VARCHAR NOT NULL, 
	status VARCHAR NOT NULL, 
	created_at VARCHAR NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (integration_id, idempotency_key), 
	FOREIGN KEY(user_id) REFERENCES users (id), 
	FOREIGN KEY(integration_id) REFERENCES integrations (id), 
	FOREIGN KEY(memory_id) REFERENCES memories (id)
)""",
        """CREATE INDEX ix_memory_approvals_user_id ON memory_approvals (user_id)""",
        """CREATE TABLE memory_versions (
	memory_id VARCHAR(36) NOT NULL, 
	version INTEGER NOT NULL, 
	snapshot JSON NOT NULL, 
	PRIMARY KEY (memory_id, version), 
	FOREIGN KEY(memory_id) REFERENCES memories (id) ON DELETE CASCADE
)""",
    ],
}


def upgrade():
    for statement in DDL[op.get_bind().dialect.name]:
        op.execute(statement)


def downgrade():
    for name in [
        "memory_versions",
        "memory_approvals",
        "memories",
        "sources",
        "integrations",
        "sessions",
        "projects",
        "audit_logs",
        "users",
    ]:
        op.drop_table(name)
