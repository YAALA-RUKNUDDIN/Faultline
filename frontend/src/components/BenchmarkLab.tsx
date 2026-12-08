import React, { useState } from 'react';
import { BarChart3, Play, Terminal } from 'lucide-react';
import { api } from '../api/client';
import type { BenchmarkSummary } from '../types/domain';

interface Props {
  benchmark: BenchmarkSummary | null;
  busy: boolean;
  onRunBenchmark: () => void;
}

export const BenchmarkLab: React.FC<Props> = ({ benchmark, busy, onRunBenchmark }) => {
  const [mcpMethod, setMcpMethod] = useState('tools/list');
  const [mcpParams, setMcpParams] = useState('{}');
  const [mcpOutput, setMcpOutput] = useState<string>('');
  const [mcpError, setMcpError] = useState<string>('');

  const handleCallMcp = async () => {
    setMcpError('');
    try {
      const parsed = JSON.parse(mcpParams || '{}');
      const res = await api.callMcpRpc(mcpMethod, parsed);
      setMcpOutput(JSON.stringify(res, null, 2));
    } catch (err) {
      setMcpError(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Comparative Evaluation Benchmark (12 Multi-Fault Scenarios)</h2>
            <div style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
              Measures FAULTLINE (Lag-Aware Causal + Counterfactual Twin + MILP) against Naive Error-Count &amp; Single-Pass Heuristics
            </div>
          </div>
          <button type="button" className="btn btn-primary" disabled={busy} onClick={onRunBenchmark}>
            <Play size={14} /> Run 12-Case Benchmark
          </button>
        </div>

        {benchmark && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div className="kpi-strip">
              <div className="panel" style={{ padding: 12 }}>
                <div className="kpi-label">FAULTLINE Accuracy</div>
                <div className="kpi-value" style={{ color: 'var(--accent-pine)' }}>
                  {(benchmark.faultline_accuracy * 100).toFixed(1)}% ({benchmark.faultline_hits}/{benchmark.total_cases})
                </div>
              </div>
              <div className="panel" style={{ padding: 12 }}>
                <div className="kpi-label">Naive Error-Count Baseline</div>
                <div className="kpi-value" style={{ color: 'var(--accent-vermilion)' }}>
                  {(benchmark.naive_error_count_accuracy * 100).toFixed(1)}% ({benchmark.naive_hits}/{benchmark.total_cases})
                </div>
              </div>
              <div className="panel" style={{ padding: 12 }}>
                <div className="kpi-label">Single-Pass Heuristic</div>
                <div className="kpi-value">
                  {(benchmark.single_pass_heuristic_accuracy * 100).toFixed(1)}% ({benchmark.heuristic_hits}/{benchmark.total_cases})
                </div>
              </div>
              <div className="panel" style={{ padding: 12 }}>
                <div className="kpi-label">Injection Block / MILP Opt</div>
                <div className="kpi-value" style={{ fontSize: 17 }}>
                  {(benchmark.injection_block_rate * 100).toFixed(0)}% / {(benchmark.milp_optimal_rate * 100).toFixed(0)}%
                </div>
              </div>
            </div>

            {/* Simple crisp SVG bar comparison */}
            <div style={{ border: '1px solid var(--border-hairline)', borderRadius: 4, padding: 12, background: 'var(--bg-canvas)' }}>
              <div className="kpi-label" style={{ marginBottom: 8 }}>
                <BarChart3 size={13} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                Root-Cause Attribution Accuracy Comparison (Mean Latency: {benchmark.mean_pipeline_latency_ms}ms)
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {[
                  { label: 'FAULTLINE (Lag-Aware + Twin)', val: benchmark.faultline_accuracy, color: 'var(--accent-pine)' },
                  { label: 'Single-Pass Topology Heuristic', val: benchmark.single_pass_heuristic_accuracy, color: 'var(--accent-cobalt)' },
                  { label: 'Naive Error-Count Baseline', val: benchmark.naive_error_count_accuracy, color: 'var(--accent-vermilion)' },
                ].map((bar) => (
                  <div key={bar.label} style={{ display: 'grid', gridTemplateColumns: '230px 1fr 56px', alignItems: 'center', gap: 10 }}>
                    <span style={{ fontSize: 12.5, fontWeight: 600 }}>{bar.label}</span>
                    <div style={{ height: 14, background: 'var(--bg-subtle)', borderRadius: 3, overflow: 'hidden' }}>
                      <div style={{ width: `${Math.round(bar.val * 100)}%`, height: '100%', background: bar.color }} />
                    </div>
                    <span className="mono" style={{ textAlign: 'right', fontSize: 12 }}>{(bar.val * 100).toFixed(1)}%</span>
                  </div>
                ))}
              </div>
            </div>

            <div style={{ maxHeight: 260, overflow: 'auto' }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Scenario</th>
                    <th>Ground Truth</th>
                    <th>Naive</th>
                    <th>Heuristic</th>
                    <th>FAULTLINE</th>
                    <th>Threats Blocked</th>
                    <th>Latency</th>
                  </tr>
                </thead>
                <tbody>
                  {benchmark.cases.map((c) => (
                    <tr key={c.case_id}>
                      <td className="mono">{c.case_id}</td>
                      <td className="mono">{c.ground_truth}</td>
                      <td>
                        <span className={`badge ${c.naive_correct ? 'badge-ok' : 'badge-critical'}`}>
                          {c.naive_pick}
                        </span>
                      </td>
                      <td>
                        <span className={`badge ${c.heuristic_correct ? 'badge-ok' : 'badge-warning'}`}>
                          {c.heuristic_pick}
                        </span>
                      </td>
                      <td>
                        <span className={`badge ${c.faultline_correct ? 'badge-ok' : 'badge-critical'}`}>
                          {c.faultline_pick}
                        </span>
                      </td>
                      <td className="mono">{c.threats_quarantined}</td>
                      <td className="mono">{c.latency_ms}ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* Interactive MCP JSON-RPC 2.0 Console */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Model Context Protocol (MCP) JSON-RPC 2.0 Inspector</h2>
            <div style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
              Live test harness against <code>POST /mcp/rpc</code> (mirrors stdio CLI server)
            </div>
          </div>
          <button type="button" className="btn btn-secondary" onClick={handleCallMcp}>
            <Terminal size={14} /> Invoke MCP RPC
          </button>
        </div>

        <div className="grid-2">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              <span className="kpi-label">MCP Method</span>
              <select
                className="select-field"
                value={mcpMethod}
                onChange={(e) => {
                  const m = e.target.value;
                  setMcpMethod(m);
                  if (m === 'tools/call') {
                    setMcpParams(
                      JSON.stringify(
                        { name: 'analyze_drift', arguments: { workspace_id: 'ws-kestrel-cascade' } },
                        null,
                        2,
                      ),
                    );
                  } else if (m === 'resources/read') {
                    setMcpParams(
                      JSON.stringify({ uri: 'faultline://workspace/ws-kestrel-cascade/iac' }, null, 2),
                    );
                  } else {
                    setMcpParams('{}');
                  }
                }}
              >
                <option value="initialize">initialize</option>
                <option value="tools/list">tools/list</option>
                <option value="tools/call">tools/call</option>
                <option value="resources/list">resources/list</option>
                <option value="resources/read">resources/read</option>
              </select>
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              <span className="kpi-label">JSON-RPC Params</span>
              <textarea
                className="code-block"
                style={{ width: '100%', minHeight: 130, resize: 'vertical' }}
                value={mcpParams}
                onChange={(e) => setMcpParams(e.target.value)}
              />
            </label>
            {mcpError && <div style={{ color: 'var(--accent-vermilion)', fontSize: 12 }}>{mcpError}</div>}
          </div>
          <div>
            <div className="kpi-label" style={{ marginBottom: 4 }}>MCP Response</div>
            <pre className="code-block" style={{ minHeight: 190 }}>
              {mcpOutput || '// Click "Invoke MCP RPC" to inspect live protocol output'}
            </pre>
          </div>
        </div>
      </div>
    </div>
  );
};
