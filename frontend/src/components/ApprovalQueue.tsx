import React, { useState } from 'react';
import { Check, FileDiff, Lock, ShieldCheck, X } from 'lucide-react';
import type { ApprovalRecord } from '../types/domain';

interface Props {
  approvals: ApprovalRecord[];
  auditStatus: { valid: boolean; checked_entries: number; head_hash?: string; reason: string } | null;
  auditLogs: Array<{
    seq: number;
    event_id: string;
    actor: string;
    action: string;
    resource: string;
    entry_hash: string;
    created_at: string;
  }>;
  busy: boolean;
  onDecide: (approvalId: string, decision: 'approve' | 'reject', note: string) => void;
  onVerifyAudit: () => void;
}

export const ApprovalQueue: React.FC<Props> = ({
  approvals,
  auditStatus,
  auditLogs,
  busy,
  onDecide,
  onVerifyAudit,
}) => {
  const [noteById, setNoteById] = useState<Record<string, string>>({});

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Human-Gated Remediation Queue (PuLP MILP Patches)</h2>
            <div style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
              Agents cannot mutate Core/Vault IaC manifests directly; every optimal patch requires explicit approval
            </div>
          </div>
          <span className="badge badge-info">
            <Lock size={12} /> HITL Gate Active
          </span>
        </div>

        {approvals.length === 0 ? (
          <div className="status-banner">
            No pending or decided remediation requests for this workspace yet. Run a multi-agent investigation to generate an optimal YAML patch.
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            {approvals.map((apr) => (
              <div
                key={apr.id}
                style={{
                  border: '1px solid var(--border-hairline)',
                  borderRadius: 4,
                  padding: 14,
                  background: 'var(--bg-canvas)',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                  <div>
                    <strong style={{ fontSize: 15, fontFamily: 'var(--font-display)' }}>{apr.title}</strong>
                    <div style={{ fontSize: 12.5, color: 'var(--ink-secondary)', marginTop: 2 }}>{apr.rationale}</div>
                  </div>
                  <span
                    className={`badge ${
                      apr.status === 'applied'
                        ? 'badge-ok'
                        : apr.status === 'rejected'
                          ? 'badge-critical'
                          : 'badge-warning'
                    }`}
                  >
                    {apr.status.toUpperCase()}
                  </span>
                </div>

                {apr.optimization.selected_actions && (
                  <div style={{ marginTop: 10, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    {apr.optimization.selected_actions.map((act) => (
                      <span key={act.id} className="badge badge-neutral">
                        {act.description} (cost {act.cost})
                      </span>
                    ))}
                  </div>
                )}

                <div style={{ marginTop: 10 }}>
                  <div className="kpi-label" style={{ marginBottom: 4 }}>
                    <FileDiff size={12} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                    Unified IaC YAML Diff
                  </div>
                  <pre className="code-block" style={{ maxHeight: 240 }}>
                    {apr.unified_diff.split('\n').map((line, i) => {
                      const cls =
                        line.startsWith('+') && !line.startsWith('+++')
                          ? 'diff-line-add'
                          : line.startsWith('-') && !line.startsWith('---')
                            ? 'diff-line-del'
                            : 'diff-line-ctx';
                      return (
                        <span key={i} className={cls}>
                          {line}
                        </span>
                      );
                    })}
                  </pre>
                </div>

                {apr.status === 'pending' ? (
                  <div style={{ marginTop: 10, display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                    <input
                      type="text"
                      aria-label={`Reviewer note for ${apr.title}`}
                      className="input-field"
                      placeholder="Reviewer approval note (optional)..."
                      style={{ flex: 1, minWidth: 220 }}
                      value={noteById[apr.id] || ''}
                      onChange={(e) => setNoteById((prev) => ({ ...prev, [apr.id]: e.target.value }))}
                    />
                    <button
                      type="button"
                      className="btn btn-pine"
                      disabled={busy}
                      onClick={() => onDecide(apr.id, 'approve', noteById[apr.id] || 'Approved via workbench')}
                    >
                      <Check size={14} /> Approve &amp; Apply Patch
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={busy}
                      onClick={() => onDecide(apr.id, 'reject', noteById[apr.id] || 'Rejected by reviewer')}
                    >
                      <X size={14} /> Reject
                    </button>
                  </div>
                ) : (
                  <div className="mono" style={{ marginTop: 8, fontSize: 11.5, color: 'var(--ink-secondary)' }}>
                    Reviewed by {apr.reviewer} | Note: {apr.review_note || '—'}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* SHA-256 Hash-Chained Audit Log */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Tamper-Evident SHA-256 Audit Chain</h2>
            <div style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
              Append-only cryptographic chain linking every investigation, approval, and webhook event
            </div>
          </div>
          <button type="button" className="btn btn-secondary" onClick={onVerifyAudit}>
            <ShieldCheck size={14} /> Verify Chain Integrity
          </button>
        </div>

        {auditStatus && (
          <div
            className="status-banner"
            style={{
              marginBottom: 12,
              borderColor: auditStatus.valid ? 'var(--accent-pine)' : 'var(--accent-vermilion)',
              background: auditStatus.valid ? 'var(--accent-pine-soft)' : 'var(--accent-vermilion-soft)',
            }}
          >
            <span>
              <strong>{auditStatus.valid ? 'CHAIN INTACT' : 'TAMPERING DETECTED'}:</strong>{' '}
              {auditStatus.checked_entries} entries verified ({auditStatus.reason})
            </span>
            {auditStatus.head_hash && (
              <span className="mono" style={{ fontSize: 11 }}>
                head: {auditStatus.head_hash.slice(0, 18)}...
              </span>
            )}
          </div>
        )}

        <div style={{ maxHeight: 260, overflow: 'auto' }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Seq</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Resource</th>
                <th>SHA-256 Entry Hash</th>
              </tr>
            </thead>
            <tbody>
              {auditLogs.map((log) => (
                <tr key={log.event_id}>
                  <td className="mono">{log.seq}</td>
                  <td className="mono">{log.actor}</td>
                  <td className="mono">{log.action}</td>
                  <td className="mono">{log.resource}</td>
                  <td className="mono" style={{ fontSize: 11 }}>{log.entry_hash.slice(0, 24)}...</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
