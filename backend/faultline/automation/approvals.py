"""Human-in-the-loop approval queue and policy-gated patch execution."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from faultline.automation.patches import apply_iac_patch_and_recompute_drift
from faultline.automation.webhooks import emit_outbound_webhook_event
from faultline.models.db import ApprovalRequestRow, WorkspaceRow
from faultline.security.audit import append_audit_event


def decide_approval(
    db: Session,
    *,
    approval_id: str,
    decision: str,
    reviewer: str,
    note: str = "",
) -> dict:
    row = db.get(ApprovalRequestRow, approval_id)
    if not row:
        raise ValueError(f"Approval request '{approval_id}' not found.")
    if row.status not in ("pending",):
        raise ValueError(f"Approval request '{approval_id}' already decided as '{row.status}'.")

    now = datetime.now(timezone.utc)
    row.reviewer = reviewer
    row.review_note = note
    row.decided_at = now

    if decision == "reject":
        row.status = "rejected"
        append_audit_event(
            db,
            actor=reviewer,
            action="approval.rejected",
            resource=f"approval:{row.id}",
            workspace_id=row.workspace_id,
            details={"note": note},
        )
        db.commit()
        return {"approval_id": row.id, "status": row.status, "drift_after": None}

    if decision != "approve":
        raise ValueError("Decision must be 'approve' or 'reject'.")

    workspace = db.get(WorkspaceRow, row.workspace_id)
    if not workspace:
        raise ValueError(f"Workspace '{row.workspace_id}' not found.")

    drift_after = apply_iac_patch_and_recompute_drift(db, workspace, row.patched_iac_yaml)
    row.status = "applied"

    emit_outbound_webhook_event(
        event_type="remediation.patch_applied",
        workspace_id=row.workspace_id,
        payload={
            "approval_id": row.id,
            "reviewer": reviewer,
            "new_drift_score": drift_after["drift_score"],
            "new_max_retry_amplification": drift_after["max_retry_amplification"],
        },
    )

    append_audit_event(
        db,
        actor=reviewer,
        action="approval.approved_and_applied",
        resource=f"approval:{row.id}",
        workspace_id=row.workspace_id,
        details={
            "investigation_id": row.investigation_id,
            "new_drift_score": drift_after["drift_score"],
        },
    )
    db.commit()
    return {
        "approval_id": row.id,
        "status": row.status,
        "drift_after": drift_after,
    }
