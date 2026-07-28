"""add run execution profiles

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "run_stage_profiles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("workflow_id", sa.String(length=36), nullable=False),
        sa.Column("stage", sa.String(length=40), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("requested_provider", sa.String(length=40), nullable=True),
        sa.Column("requested_model", sa.String(length=200), nullable=True),
        sa.Column(
            "requested_effort",
            sa.String(length=20),
            nullable=False,
            server_default="automatic",
        ),
        sa.Column("effective_provider", sa.String(length=40), nullable=True),
        sa.Column("effective_model", sa.String(length=200), nullable=True),
        sa.Column(
            "effective_effort",
            sa.String(length=20),
            nullable=False,
            server_default="automatic",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["workflow_id"],
            ["workflows.workflow_id"],
            name=op.f("fk_run_stage_profiles_workflow_id_workflows"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_run_stage_profiles")),
        sa.UniqueConstraint(
            "workflow_id",
            "stage",
            name=op.f("uq_run_stage_profiles_workflow_id"),
        ),
    )
    with op.batch_alter_table("run_stage_profiles") as batch_op:
        batch_op.create_index(
            batch_op.f("ix_run_stage_profiles_workflow_id"),
            ["workflow_id"],
            unique=False,
        )

    for table in ("workflow_steps", "provider_usage"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.add_column(
                sa.Column(
                    "execution_mode",
                    sa.String(length=20),
                    nullable=False,
                    server_default="automatic",
                )
            )
            batch_op.add_column(
                sa.Column(
                    "requested_effort",
                    sa.String(length=20),
                    nullable=False,
                    server_default="automatic",
                )
            )
            batch_op.add_column(
                sa.Column(
                    "effective_effort",
                    sa.String(length=20),
                    nullable=False,
                    server_default="automatic",
                )
            )


def downgrade() -> None:
    for table in ("provider_usage", "workflow_steps"):
        with op.batch_alter_table(table) as batch_op:
            batch_op.drop_column("effective_effort")
            batch_op.drop_column("requested_effort")
            batch_op.drop_column("execution_mode")

    with op.batch_alter_table("run_stage_profiles") as batch_op:
        batch_op.drop_index(batch_op.f("ix_run_stage_profiles_workflow_id"))
    op.drop_table("run_stage_profiles")
