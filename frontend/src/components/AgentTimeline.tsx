import React, { useState } from 'react';
import { CheckCircle2, Cpu, Download, PauseCircle, Play, RotateCcw, ShieldCheck, XCircle } from 'lucide-react';
import type { InvestigationRecord } from '../types/domain';

interface Props {
  investigations: InvestigationRecord[];
  activeInvestigation: InvestigationRecord | null;
  liveEvents: Array<{ agent_name: string; status: string; summary: string; timestamp?: string }>;
  busy: boolean;
  llmMode: 'deterministic' | 'auto';
  onChangeLlmMode: (m: 'deterministic' | 'auto') => void;
  onRunNormal: () => void;
  onRunCrashDrill: () => void;
  onResume: (invId: string) => void;
  onSelectInvestigation: (inv: InvestigationRecord) => void;
}

export const AgentTimeline: React.FC<Props> = ({
  investigations,
  activeInvestigation,
  liveEvents,
  busy,
  llmMode,
  onChangeLlmMode,
  onRunNormal,
  onRunCrashDrill,
  onResume,
  onSelectInvestigation,
}) => {
  const [showProv, setShowProv] = useState(false);

  const downloadJson = (filename: string, obj: unknown) => {
    const blob = new Blob([JSON.stringify(obj, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const downloadMd = (filename: string, text: string) => {
    const blob = new Blob([text], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">6-Agent Forensics Council &amp; Checkpoint Recovery</h2>
            <div style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
              Supervisor -&gt; [Topology, Causal] -&gt; Adversarial Falsifier (Chaos Twin) -&gt; Security Auditor -&gt; Remediation Architect (PuLP MILP)
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
            <select
              className="select-field"
              aria-label="LLM execution mode"
              value={llmMode}
              onChange={(e) => onChangeLlmMode(e.target.value as 'deterministic' | 'auto')}
            >
              <option value="deterministic">Engine: Deterministic Neuro-Symbolic</option>
              <option value="auto">Engine: Gemini 2.5 Flash + Circuit Breaker</option>
            </select>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={onRunNormal}>
              <Play size={14} /> Run Full Investigation
            </button>
            <button type="button" className="btn btn-secondary" disabled={busy} onClick={onRunCrashDrill}>
              <PauseCircle size={14} /> Scenario 3: Crash + Outage Drill
            </button>
          </div>
        </div>

        {activeInvestigation?.status === 'paused_on_error' && (
          <div
            className="status-banner"
            style={{
              marginBottom: 14,
              borderColor: 'var(--accent-vermilion)',
              background: 'var(--accent-vermilion-soft)',
            }}
          >
            <div>
              <strong>Controlled Crash Captured:</strong> {activeInvestigation.error_message} (
              {activeInvestigation.checkpoints.length} checkpoints persisted safely in SQLite WAL)
            </div>
            <button
              type="button"
              className="btn btn-pine"
              disabled={busy}
              onClick={() => onResume(activeInvestigation.id)}
            >
              <RotateCcw size={14} /> Resume From Checkpoint
            </button>
          </div>
        )}

        <div className="grid-3-2">
          {/* Left: Checkpoints + Agent Messages */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div className="kpi-label">Durable Execution Checkpoints &amp; Handoff Log</div>
            {activeInvestigation ? (
              <>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  {activeInvestigation.checkpoints.map((cp) => {
                    const reused = activeInvestigation.summary.reused_checkpoints?.includes(cp.step_name);
                    return (
                      <div
                        key={cp.id}
                        style={{
                          border: '1px solid var(--border-hairline)',
                          borderRadius: 4,
                          padding: '6px 10px',
                          background: reused ? 'var(--accent-cobalt-soft)' : 'var(--accent-pine-soft)',
                          fontSize: 12,
                        }}
                      >
                        <div className="mono" style={{ fontWeight: 700 }}>
                          {cp.step_order + 1}. {cp.agent_name}
                        </div>
                        <div className="mono" style={{ fontSize: 11 }}>
                          {cp.step_name} {reused ? '[REUSED]' : '[SAVED]'}
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {activeInvestigation.messages.map((m) => (
                    <div
                      key={m.id}
                      style={{
                        border: '1px solid var(--border-hairline)',
                        borderRadius: 4,
                        padding: '9px 12px',
                        background: 'var(--bg-canvas)',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12 }}>
                        <span className="mono" style={{ fontWeight: 700 }}>
                          {m.sender} -&gt; {m.recipient}
                        </span>
                        <span className="badge badge-neutral">{m.message_type}</span>
                      </div>
                      <div style={{ marginTop: 4, fontSize: 13 }}>{m.content.summary}</div>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <div className="status-banner">
                Run an investigation above to observe multi-agent debate, counterfactual verification, and PROV-AGENT lineage.
              </div>
            )}

            {liveEvents.length > 0 && (
              <div>
                <div className="kpi-label" style={{ marginBottom: 6 }}>Live WebSocket Stream Events</div>
                <pre className="code-block" style={{ maxHeight: 150 }}>
                  {liveEvents.map((ev) => `[${ev.status}] ${ev.agent_name}: ${ev.summary}`).join('\n')}
                </pre>
              </div>
            )}
          </div>

          {/* Right: Adversarial Debate + Outcome Summary */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {activeInvestigation && activeInvestigation.status === 'completed' && (
              <>
                <div
                  style={{
                    border: '1px solid var(--border-hairline)',
                    borderRadius: 4,
                    padding: 12,
                    background: 'var(--bg-canvas)',
                  }}
                >
                  <div className="kpi-label">Verified Root Cause Verdict</div>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: 6 }}>
                    <span className="mono" style={{ fontSize: 18, fontWeight: 700, color: 'var(--accent-vermilion)' }}>
                      {activeInvestigation.root_cause_service}
                    </span>
                    <span className="badge badge-ok">
                      Confidence {(activeInvestigation.confidence * 100).toFixed(1)}%
                    </span>
                  </div>
                  {activeInvestigation.summary.lag_trap_avoided && (
                    <div style={{ marginTop: 8, fontSize: 12.5, color: 'var(--accent-pine)', fontWeight: 600 }}>
                      <ShieldCheck size={14} style={{ verticalAlign: 'middle', marginRight: 5 }} />
                      Lag Trap Avoided: Naive error-count picked &apos;
                      {activeInvestigation.summary.naive_error_count_pick}&apos;
                    </div>
                  )}
                  <div className="mono" style={{ fontSize: 11.5, marginTop: 6, color: 'var(--ink-secondary)' }}>
                    Twin Availability: {((activeInvestigation.summary.baseline_min_availability ?? 0) * 100).toFixed(1)}% -&gt;{' '}
                    {((activeInvestigation.summary.patched_min_availability ?? 0) * 100).toFixed(1)}% | MILP Cost:{' '}
                    {activeInvestigation.summary.optimization?.total_cost ?? 0}
                  </div>
                </div>

                <div className="kpi-label">Adversarial Falsifier Counterfactual Trials</div>
                {activeInvestigation.summary.assessments?.map((a) => (
                  <div
                    key={a.service}
                    style={{
                      border: '1px solid var(--border-hairline)',
                      borderLeft: `3px solid ${
                        a.verdict === 'confirmed'
                          ? 'var(--accent-pine)'
                          : a.verdict === 'refuted'
                            ? 'var(--accent-vermilion)'
                            : 'var(--accent-ochre)'
                      }`,
                      borderRadius: 4,
                      padding: '8px 10px',
                      background: 'var(--bg-surface)',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span className="mono" style={{ fontWeight: 700 }}>{a.service}</span>
                      <span
                        className={`badge ${
                          a.verdict === 'confirmed'
                            ? 'badge-ok'
                            : a.verdict === 'refuted'
                              ? 'badge-critical'
                              : 'badge-warning'
                        }`}
                      >
                        {a.verdict === 'confirmed' ? <CheckCircle2 size={11} /> : <XCircle size={11} />}
                        {a.verdict.toUpperCase()} | fit {a.counterfactual_fit_score.toFixed(2)}
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 4 }}>{a.rationale}</div>
                  </div>
                ))}

                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  {activeInvestigation.provenance && (
                    <button
                      type="button"
                      className="btn"
                      onClick={() => setShowProv((s) => !s)}
                    >
                      <Cpu size={14} /> {showProv ? 'Hide' : 'Inspect'} W3C PROV-AGENT
                    </button>
                  )}
                  {activeInvestigation.provenance && (
                    <button
                      type="button"
                      className="btn"
                      onClick={() =>
                        downloadJson(`${activeInvestigation.id}_prov.json`, activeInvestigation.provenance)
                      }
                    >
                      <Download size={14} /> Export PROV-JSON
                    </button>
                  )}
                  {activeInvestigation.postmortem_markdown && (
                    <button
                      type="button"
                      className="btn"
                      onClick={() =>
                        downloadMd(`${activeInvestigation.id}_postmortem.md`, activeInvestigation.postmortem_markdown)
                      }
                    >
                      <Download size={14} /> Postmortem MD
                    </button>
                  )}
                </div>

                {showProv && activeInvestigation.provenance && (
                  <pre className="code-block" style={{ maxHeight: 220 }}>
                    {JSON.stringify(activeInvestigation.provenance, null, 2)}
                  </pre>
                )}
              </>
            )}

            {investigations.length > 1 && (
              <div>
                <div className="kpi-label" style={{ marginBottom: 6 }}>Investigation History ({investigations.length})</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  {investigations.slice(0, 5).map((inv) => (
                    <button
                      key={inv.id}
                      type="button"
                      className="btn"
                      style={{ justifyContent: 'space-between' }}
                      onClick={() => onSelectInvestigation(inv)}
                    >
                      <span className="mono">{inv.id}</span>
                      <span className={`badge ${inv.status === 'completed' ? 'badge-ok' : 'badge-warning'}`}>
                        {inv.status}
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
