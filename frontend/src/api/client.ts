import type {
  ApprovalRecord,
  BenchmarkSummary,
  DriftReport,
  InvestigationRecord,
  SimulationResult,
  WorkspaceDetail,
  WorkspaceSummary,
} from '../types/domain';

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () =>
    req<{
      status: string;
      version: string;
      llm_mode: string;
      gemini_key_configured: boolean;
      circuit_breaker_state: string;
    }>('/health'),

  listWorkspaces: () => req<WorkspaceSummary[]>('/api/workspaces'),
  getWorkspace: (id: string) => req<WorkspaceDetail>(`/api/workspaces/${id}`),
  createWorkspace: (payload: {
    name: string;
    description: string;
    iac_yaml: string;
    policy_yaml: string;
    telemetry_jsonl: string;
  }) => req<{ id: string; drift_score: number; threats_detected: number }>('/api/workspaces', {
    method: 'POST',
    body: JSON.stringify(payload),
  }),

  runDrift: (id: string) => req<DriftReport>(`/api/workspaces/${id}/drift`, { method: 'POST' }),
  runCausal: (id: string) => req<Record<string, unknown>>(`/api/workspaces/${id}/causal`, { method: 'POST' }),

  simulateFault: (
    id: string,
    payload: {
      target_service: string;
      fault_type: string;
      severity: number;
      start_tick: number;
      duration_ticks: number;
      total_ticks: number;
      load_multiplier: number;
    },
  ) =>
    req<SimulationResult>(`/api/workspaces/${id}/simulate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  startInvestigation: (
    id: string,
    payload: { llm_mode: string; inject_crash_after_step?: string | null; inject_llm_failure?: boolean },
  ) =>
    req<InvestigationRecord>(`/api/workspaces/${id}/investigate`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  resumeInvestigation: (invId: string, payload: { llm_mode: string; inject_llm_failure?: boolean }) =>
    req<InvestigationRecord>(`/api/investigations/${invId}/resume`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listInvestigations: (wsId: string) =>
    req<InvestigationRecord[]>(`/api/workspaces/${wsId}/investigations`),

  listApprovals: (wsId: string) => req<ApprovalRecord[]>(`/api/workspaces/${wsId}/approvals`),
  decideApproval: (approvalId: string, decision: 'approve' | 'reject', note: string) =>
    req<{ approval_id: string; status: string; drift_after: DriftReport | null }>(
      `/api/approvals/${approvalId}/decide`,
      { method: 'POST', body: JSON.stringify({ decision, note }) },
    ),

  verifyAuditChain: () =>
    req<{ valid: boolean; checked_entries: number; head_hash?: string; reason: string }>(
      '/api/audit-logs/verify',
    ),
  listAuditLogs: () =>
    req<
      Array<{
        seq: number;
        event_id: string;
        actor: string;
        action: string;
        resource: string;
        entry_hash: string;
        created_at: string;
      }>
    >('/api/audit-logs'),

  runBenchmark: () => req<BenchmarkSummary>('/api/benchmarks/run', { method: 'POST' }),
  getLatestBenchmark: () => req<BenchmarkSummary>('/api/benchmarks/latest'),

  callMcpRpc: (method: string, params: Record<string, unknown> = {}) =>
    req<Record<string, unknown>>('/mcp/rpc', {
      method: 'POST',
      body: JSON.stringify({ jsonrpc: '2.0', id: Date.now(), method, params }),
    }),
};
