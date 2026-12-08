import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  Bot,
  Moon,
  Network,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sun,
} from 'lucide-react';
import { api } from './api/client';
import { AgentTimeline } from './components/AgentTimeline';
import { ApprovalQueue } from './components/ApprovalQueue';
import { ArtifactInspector } from './components/ArtifactInspector';
import { BenchmarkLab } from './components/BenchmarkLab';
import { BrandMark } from './components/BrandMark';
import { ChaosSimulator } from './components/ChaosSimulator';
import { TopologyCanvas } from './components/TopologyCanvas';
import type {
  ApprovalRecord,
  BenchmarkSummary,
  InvestigationRecord,
  SimulationResult,
  WorkspaceDetail,
  WorkspaceSummary,
} from './types/domain';

type TabKey = 'topology' | 'agents' | 'chaos' | 'governance' | 'benchmarks';

export const App: React.FC = () => {
  const [theme, setTheme] = useState<'light' | 'dark'>('light');
  const [tab, setTab] = useState<TabKey>('topology');
  const [health, setHealth] = useState<{ status: string; llm_mode: string; gemini_key_configured: boolean; circuit_breaker_state: string } | null>(null);

  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [selectedWsId, setSelectedWsId] = useState<string>('');
  const [workspace, setWorkspace] = useState<WorkspaceDetail | null>(null);

  const [activeLayers, setActiveLayers] = useState({ blueprint: true, iac: true, runtime: true });
  const [investigations, setInvestigations] = useState<InvestigationRecord[]>([]);
  const [activeInvestigation, setActiveInvestigation] = useState<InvestigationRecord | null>(null);
  const [liveEvents, setLiveEvents] = useState<Array<{ agent_name: string; status: string; summary: string }>>([]);
  const [llmMode, setLlmMode] = useState<'deterministic' | 'auto'>('deterministic');

  // Chaos Twin state
  const [simTarget, setSimTarget] = useState('vault-ledger-db');
  const [simFault, setSimFault] = useState('pool_exhaustion');
  const [simSeverity, setSimSeverity] = useState(0.85);
  const [simLoad, setSimLoad] = useState(1.2);
  const [simResult, setSimResult] = useState<SimulationResult | null>(null);

  // Governance & Benchmarks
  const [approvals, setApprovals] = useState<ApprovalRecord[]>([]);
  const [auditStatus, setAuditStatus] = useState<{ valid: boolean; checked_entries: number; head_hash?: string; reason: string } | null>(null);
  const [auditLogs, setAuditLogs] = useState<Array<{ seq: number; event_id: string; actor: string; action: string; resource: string; entry_hash: string; created_at: string }>>([]);
  const [benchmark, setBenchmark] = useState<BenchmarkSummary | null>(null);

  // Custom workspace modal
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newName, setNewName] = useState('');
  const [newIac, setNewIac] = useState(
    'version: "3.9"\nservices:\n  api-gw:\n    x-zone: public\n    replicas: 2\n    timeout_ms: 800\n    retries: 3\n    depends_on: [core-db]\n  core-db:\n    x-zone: vault\n    replicas: 1\n    timeout_ms: 2500\n    retries: 0\n',
  );
  const [newTelemetry, setNewTelemetry] = useState(
    '{"trace_id":"t1","span_id":"s1","service":"core-db","timestamp_ms":1000,"duration_ms":900,"status_code":503,"is_error":true,"pool_utilization":0.95,"log_message":"pool full"}\n{"trace_id":"t1","span_id":"s2","service":"api-gw","target_service":"core-db","timestamp_ms":2000,"duration_ms":950,"status_code":504,"is_error":true,"retry_attempt":2,"log_message":"timeout"}\n',
  );

  const [busy, setBusy] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string>('');

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  const refreshWorkspaceData = useCallback(async (wsId: string) => {
    if (!wsId) return;
    try {
      const [detail, invs, aprs, logs, auditVerify] = await Promise.all([
        api.getWorkspace(wsId),
        api.listInvestigations(wsId),
        api.listApprovals(wsId),
        api.listAuditLogs(),
        api.verifyAuditChain(),
      ]);
      setWorkspace(detail);
      setInvestigations(invs);
      setActiveInvestigation((prev) => {
        if (prev && invs.some((i) => i.id === prev.id)) {
          return invs.find((i) => i.id === prev.id) || invs[0] || null;
        }
        return invs[0] || null;
      });
      setApprovals(aprs);
      setAuditLogs(logs);
      setAuditStatus(auditVerify);

      const nodes = detail.drift_report?.merged_nodes || [];
      if (nodes.length > 0) {
        setSimTarget((prevTarget) =>
          nodes.some((n) => n.id === prevTarget) ? prevTarget : nodes[nodes.length - 1].id,
        );
      }
      setErrorBanner('');
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    }
  }, []);

  const loadInitial = useCallback(async () => {
    try {
      const [h, list, bench] = await Promise.all([
        api.health(),
        api.listWorkspaces(),
        api.getLatestBenchmark().catch(() => null),
      ]);
      setHealth(h);
      setWorkspaces(list);
      if (bench) setBenchmark(bench);
      if (list.length > 0) {
        const firstId = list[0].id;
        setSelectedWsId(firstId);
        await refreshWorkspaceData(firstId);
      }
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    }
  }, [refreshWorkspaceData]);

  useEffect(() => {
    loadInitial();
  }, [loadInitial]);

  // WebSocket listener for active investigation (local dev server only; serverless uses REST)
  useEffect(() => {
    setLiveEvents([]);
    if (!activeInvestigation?.id) return;
    const isLocalHost =
      window.location.hostname === '127.0.0.1' || window.location.hostname === 'localhost';
    if (!isLocalHost) return;
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/investigations/${activeInvestigation.id}`);
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === 'heartbeat') return;
        setLiveEvents((prev) => [...prev.slice(-24), msg]);
      } catch {
        // ignore non-JSON
      }
    };
    return () => ws.close();
  }, [activeInvestigation?.id]);

  const handleSelectWorkspace = async (wsId: string) => {
    setSelectedWsId(wsId);
    setSimResult(null);
    setLiveEvents([]);
    await refreshWorkspaceData(wsId);
  };

  const handleRunInvestigation = async (crashDrill: boolean) => {
    if (!selectedWsId) return;
    setBusy(true);
    setErrorBanner('');
    try {
      const inv = await api.startInvestigation(selectedWsId, {
        llm_mode: llmMode,
        inject_crash_after_step: crashDrill ? 'causal_diagnosis' : null,
        inject_llm_failure: crashDrill,
      });
      setActiveInvestigation(inv);
      if (inv.summary?.baseline_sim) {
        setSimResult(inv.summary.baseline_sim);
      }
      await refreshWorkspaceData(selectedWsId);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleResumeInvestigation = async (invId: string) => {
    setBusy(true);
    setErrorBanner('');
    try {
      const inv = await api.resumeInvestigation(invId, { llm_mode: llmMode });
      setActiveInvestigation(inv);
      await refreshWorkspaceData(selectedWsId);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleRunSimulation = async (overrideTarget?: string) => {
    if (!selectedWsId) return;
    const target = overrideTarget || simTarget;
    setBusy(true);
    setErrorBanner('');
    try {
      const res = await api.simulateFault(selectedWsId, {
        target_service: target,
        fault_type: simFault,
        severity: simSeverity,
        start_tick: 3,
        duration_ticks: 18,
        total_ticks: 30,
        load_multiplier: simLoad,
      });
      setSimResult(res);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleDecideApproval = async (approvalId: string, decision: 'approve' | 'reject', note: string) => {
    setBusy(true);
    setErrorBanner('');
    try {
      await api.decideApproval(approvalId, decision, note);
      const list = await api.listWorkspaces();
      setWorkspaces(list);
      await refreshWorkspaceData(selectedWsId);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleCreateCustomWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setBusy(true);
    try {
      const created = await api.createWorkspace({
        name: newName.trim(),
        description: 'Custom operator workspace',
        iac_yaml: newIac,
        policy_yaml: '',
        telemetry_jsonl: newTelemetry,
      });
      const list = await api.listWorkspaces();
      setWorkspaces(list);
      setShowCreateModal(false);
      setNewName('');
      await handleSelectWorkspace(created.id);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const drift = workspace?.drift_report || null;
  const pendingApprovals = approvals.filter((a) => a.status === 'pending').length;

  return (
    <div className="app-shell">
      {/* Header */}
      <header className="top-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <BrandMark size={30} />
          <div>
            <div style={{ fontFamily: 'var(--font-display)', fontWeight: 800, fontSize: 18, letterSpacing: '0.06em' }}>
              FAULTLINE
            </div>
            <div style={{ fontSize: 11, color: 'var(--ink-secondary)' }}>
              Drift Detection · Counterfactual Chaos Twin · Multi-Agent Causal Forensics
            </div>
          </div>
        </div>

        <div className="header-controls">
          <select
            className="select-field"
            aria-label="Active workspace scenario"
            value={selectedWsId}
            onChange={(e) => handleSelectWorkspace(e.target.value)}
          >
            {workspaces.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name} (Drift {w.latest_drift_score})
              </option>
            ))}
          </select>

          <button type="button" className="btn" onClick={() => setShowCreateModal((v) => !v)}>
            <Plus size={14} /> New Workspace
          </button>

          <button
            type="button"
            className="btn"
            onClick={() => refreshWorkspaceData(selectedWsId)}
            aria-label="Refresh workspace"
          >
            <RefreshCw size={14} />
          </button>

          <button
            type="button"
            className="btn"
            onClick={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
            aria-label="Toggle color theme"
          >
            {theme === 'light' ? <Moon size={14} /> : <Sun size={14} />}
          </button>

          {health && (
            <span className="badge badge-ok">
              API OK · CB:{health.circuit_breaker_state}
            </span>
          )}
        </div>
      </header>

      {/* Navigation Tabs */}
      <nav className="nav-tabs" role="tablist" aria-label="Workbench Views">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'topology'}
          className={`nav-tab ${tab === 'topology' ? 'active' : ''}`}
          onClick={() => setTab('topology')}
        >
          <Network size={15} /> Topology &amp; Drift Map
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'agents'}
          className={`nav-tab ${tab === 'agents' ? 'active' : ''}`}
          onClick={() => setTab('agents')}
        >
          <Bot size={15} /> Multi-Agent Forensics
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'chaos'}
          className={`nav-tab ${tab === 'chaos' ? 'active' : ''}`}
          onClick={() => setTab('chaos')}
        >
          <Activity size={15} /> Chaos Twin Simulator
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'governance'}
          className={`nav-tab ${tab === 'governance' ? 'active' : ''}`}
          onClick={() => setTab('governance')}
        >
          <ShieldCheck size={15} /> Governance &amp; Patches
          {pendingApprovals > 0 && (
            <span className="badge badge-critical" style={{ marginLeft: 4 }}>
              {pendingApprovals}
            </span>
          )}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'benchmarks'}
          className={`nav-tab ${tab === 'benchmarks' ? 'active' : ''}`}
          onClick={() => setTab('benchmarks')}
        >
          <BarChart3 size={15} /> Benchmarks &amp; MCP Lab
        </button>
      </nav>

      {/* Main Container */}
      <main className="main-container">
        {errorBanner && (
          <div
            role="alert"
            aria-live="assertive"
            className="status-banner"
            style={{ borderColor: 'var(--accent-vermilion)', background: 'var(--accent-vermilion-soft)' }}
          >
            <span>{errorBanner}</span>
            <button type="button" className="btn" onClick={() => setErrorBanner('')}>
              Dismiss
            </button>
          </div>
        )}

        {showCreateModal && (
          <form
            className="panel"
            role="dialog"
            aria-label="Create Custom Ingestion Workspace"
            onSubmit={handleCreateCustomWorkspace}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setShowCreateModal(false);
            }}
          >
            <div className="panel-header">
              <h2 className="panel-title">Create Custom Ingestion Workspace</h2>
              <button type="button" className="btn" onClick={() => setShowCreateModal(false)}>
                Cancel
              </button>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <input
                type="text"
                aria-label="Custom workspace name"
                className="input-field"
                placeholder="Workspace name (e.g. Payments Mesh Staging)"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                required
              />
              <div className="grid-2">
                <label style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span className="kpi-label">IaC YAML</span>
                  <textarea
                    className="code-block"
                    style={{ minHeight: 150, width: '100%' }}
                    value={newIac}
                    onChange={(e) => setNewIac(e.target.value)}
                  />
                </label>
                <label style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                  <span className="kpi-label">Telemetry JSONL</span>
                  <textarea
                    className="code-block"
                    style={{ minHeight: 150, width: '100%' }}
                    value={newTelemetry}
                    onChange={(e) => setNewTelemetry(e.target.value)}
                  />
                </label>
              </div>
              <div>
                <button type="submit" className="btn btn-primary" disabled={busy}>
                  Ingest &amp; Analyze Workspace
                </button>
              </div>
            </div>
          </form>
        )}

        {/* Top KPI Telemetry Strip */}
        {workspace && (
          <div className="kpi-strip">
            <div className="panel" style={{ padding: 12 }}>
              <div className="kpi-label">Drift Severity Index</div>
              <div
                className="kpi-value"
                style={{
                  color:
                    (drift?.drift_score ?? 0) > 40
                      ? 'var(--accent-vermilion)'
                      : 'var(--accent-pine)',
                }}
              >
                {drift?.drift_score ?? 0} / 100
              </div>
            </div>
            <div className="panel" style={{ padding: 12 }}>
              <div className="kpi-label">Max Retry Amplification</div>
              <div
                className="kpi-value"
                style={{
                  color:
                    (drift?.max_retry_amplification ?? 1) > 4
                      ? 'var(--accent-vermilion)'
                      : 'var(--accent-pine)',
                }}
              >
                {drift?.max_retry_amplification ?? 1}x
              </div>
            </div>
            <div className="panel" style={{ padding: 12 }}>
              <div className="kpi-label">Quarantined Threats</div>
              <div
                className="kpi-value"
                style={{
                  color: workspace.threats.length > 0 ? 'var(--accent-ochre)' : 'var(--ink-primary)',
                }}
              >
                {workspace.threats.length}
              </div>
            </div>
            <div className="panel" style={{ padding: 12 }}>
              <div className="kpi-label">Confirmed Root Cause</div>
              <div className="kpi-value" style={{ fontSize: 16 }}>
                {activeInvestigation?.root_cause_service || 'Pending Investigation'}
              </div>
            </div>
          </div>
        )}

        {workspace && tab === 'topology' && (
          <>
            <TopologyCanvas
              driftReport={drift}
              activeLayers={activeLayers}
              onToggleLayer={(layer) =>
                setActiveLayers((prev) => ({ ...prev, [layer]: !prev[layer] }))
              }
              onQuickSimulate={(svcId) => {
                setSimTarget(svcId);
                setTab('chaos');
                handleRunSimulation(svcId);
              }}
            />
            <ArtifactInspector workspace={workspace} />
          </>
        )}

        {workspace && tab === 'agents' && (
          <AgentTimeline
            investigations={investigations}
            activeInvestigation={activeInvestigation}
            liveEvents={liveEvents}
            busy={busy}
            llmMode={llmMode}
            onChangeLlmMode={setLlmMode}
            onRunNormal={() => handleRunInvestigation(false)}
            onRunCrashDrill={() => handleRunInvestigation(true)}
            onResume={handleResumeInvestigation}
            onSelectInvestigation={setActiveInvestigation}
          />
        )}

        {workspace && tab === 'chaos' && (
          <ChaosSimulator
            nodes={drift?.merged_nodes || []}
            targetService={simTarget}
            faultType={simFault}
            severity={simSeverity}
            loadMultiplier={simLoad}
            busy={busy}
            simResult={simResult || activeInvestigation?.summary?.baseline_sim || null}
            patchedSimResult={
              simResult &&
              activeInvestigation?.summary?.baseline_sim &&
              (simResult.request.target_service !== activeInvestigation.summary.baseline_sim.request.target_service ||
                simResult.request.fault_type !== activeInvestigation.summary.baseline_sim.request.fault_type)
                ? null
                : activeInvestigation?.summary?.patched_sim || null
            }
            onChangeTarget={setSimTarget}
            onChangeFaultType={setSimFault}
            onChangeSeverity={setSimSeverity}
            onChangeLoad={setSimLoad}
            onRunSim={() => handleRunSimulation()}
          />
        )}

        {workspace && tab === 'governance' && (
          <ApprovalQueue
            approvals={approvals}
            auditStatus={auditStatus}
            auditLogs={auditLogs}
            busy={busy}
            onDecide={handleDecideApproval}
            onVerifyAudit={async () => {
              try {
                const res = await api.verifyAuditChain();
                setAuditStatus(res);
              } catch (err) {
                setErrorBanner(err instanceof Error ? err.message : String(err));
              }
            }}
          />
        )}

        {tab === 'benchmarks' && (
          <BenchmarkLab
            benchmark={benchmark}
            busy={busy}
            onRunBenchmark={async () => {
              setBusy(true);
              try {
                const res = await api.runBenchmark();
                setBenchmark(res);
              } catch (err) {
                setErrorBanner(err instanceof Error ? err.message : String(err));
              } finally {
                setBusy(false);
              }
            }}
          />
        )}
      </main>
    </div>
  );
};
export default App;
