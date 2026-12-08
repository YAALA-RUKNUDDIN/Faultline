"""Initial FAULTLINE schema.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("scenario_key", sa.String(64), nullable=False, server_default="custom"),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("iac_yaml", sa.Text(), nullable=False, server_default=""),
        sa.Column("policy_yaml", sa.Text(), nullable=False, server_default=""),
        sa.Column("diagram_path", sa.String(512), nullable=False, server_default=""),
        sa.Column("diagram_svg_path", sa.String(512), nullable=False, server_default=""),
        sa.Column("telemetry_path", sa.String(512), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "artifacts",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("workspace_id", sa.String(64), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), index=True),
        sa.Column("artifact_type", sa.String(32), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("raw_content_or_path", sa.Text(), nullable=False, server_default=""),
        sa.Column("parsed_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("threats_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "topology_snapshots",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("workspace_id", sa.String(64), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), index=True),
        sa.Column("blueprint_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("iac_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("runtime_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("policy_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "drift_reports",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("workspace_id", sa.String(64), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), index=True),
        sa.Column("report_json", sa.Text(), nullable=False),
        sa.Column("drift_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "investigations",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("workspace_id", sa.String(64), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), index=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending", index=True),
        sa.Column("current_step", sa.String(64), nullable=False, server_default="init"),
        sa.Column("llm_mode_used", sa.String(32), nullable=False, server_default="deterministic"),
        sa.Column("llm_telemetry_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("root_cause_service", sa.String(128), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("summary_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("postmortem_markdown", sa.Text(), nullable=False, server_default=""),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "agent_checkpoints",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("investigation_id", sa.String(64), sa.ForeignKey("investigations.id", ondelete="CASCADE"), index=True),
        sa.Column("step_name", sa.String(64), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("agent_name", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="completed"),
        sa.Column("payload_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "agent_messages",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("investigation_id", sa.String(64), sa.ForeignKey("investigations.id", ondelete="CASCADE"), index=True),
        sa.Column("sender", sa.String(64), nullable=False),
        sa.Column("recipient", sa.String(64), nullable=False),
        sa.Column("message_type", sa.String(64), nullable=False),
        sa.Column("content_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "prov_records",
        sa.Column("investigation_id", sa.String(64), sa.ForeignKey("investigations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("prov_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "approval_requests",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("workspace_id", sa.String(64), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), index=True),
        sa.Column("investigation_id", sa.String(64), sa.ForeignKey("investigations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending", index=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column("unified_diff", sa.Text(), nullable=False, server_default=""),
        sa.Column("patched_iac_yaml", sa.Text(), nullable=False, server_default=""),
        sa.Column("previous_iac_yaml", sa.Text(), nullable=False, server_default=""),
        sa.Column("optimization_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("reviewer", sa.String(128), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True)),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "audit_logs",
        sa.Column("seq", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("event_id", sa.String(64), unique=True, nullable=False),
        sa.Column("workspace_id", sa.String(64), nullable=True, index=True),
        sa.Column("actor", sa.String(64), nullable=False),
        sa.Column("action", sa.String(128), nullable=False),
        sa.Column("resource", sa.String(256), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("prev_hash", sa.String(64), nullable=False),
        sa.Column("entry_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "webhook_events",
        sa.Column("idempotency_key", sa.String(128), primary_key=True),
        sa.Column("workspace_id", sa.String(64), nullable=False, index=True),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("payload_sha256", sa.String(64), nullable=False),
        sa.Column("investigation_id", sa.String(64), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="accepted"),
        sa.Column("created_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    for table in [
        "webhook_events",
        "audit_logs",
        "approval_requests",
        "prov_records",
        "agent_messages",
        "agent_checkpoints",
        "investigations",
        "drift_reports",
        "topology_snapshots",
        "artifacts",
        "workspaces",
    ]:
        op.drop_table(table)
