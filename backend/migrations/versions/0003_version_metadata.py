"""Store metadata with the document version that was reviewed."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003_version_metadata"
down_revision = "0002_document_reference"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("document_versions", sa.Column("source_metadata", JSONB(), nullable=True))


def downgrade():
    op.drop_column("document_versions", "source_metadata")
