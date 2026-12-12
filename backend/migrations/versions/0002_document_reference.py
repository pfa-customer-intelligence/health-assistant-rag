"""Add the stable source reference of a document (DOC_T0X_NN)."""

import sqlalchemy as sa
from alembic import op

revision = "0002_document_reference"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("documents", sa.Column("reference", sa.Text(), nullable=True))
    op.create_unique_constraint("uq_documents_reference", "documents", ["reference"])


def downgrade():
    op.drop_constraint("uq_documents_reference", "documents", type_="unique")
    op.drop_column("documents", "reference")
