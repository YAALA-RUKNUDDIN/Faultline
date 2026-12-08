import React from 'react';
import { Activity, Play } from 'lucide-react';
import type { ServiceNode, SimulationResult } from '../types/domain';

interface Props {
  nodes: ServiceNode[];
  targetService: string;
  faultType: string;
  severity: number;
  loadMultiplier: number;
  busy: boolean;
  simResult: SimulationResult | null;
  patchedSimResult: SimulationResult | null;
  onChangeTarget: (s: string) => void;
  onChangeFaultType: (f: string) => void;
  onChangeSeverity: (v: number) => void;
  onChangeLoad: (v: number) => void;
  onRunSim: () => void;
}

export const ChaosSimulator: React.FC<Props> = ({
  nodes,
  targetService,
  faultType,
  severity,
  loadMultiplier,
  busy,
  simResult,
  patchedSimResult,
  onChangeTarget,
  onChangeFaultType,
  onChangeSeverity,
  onChangeLoad,
  onRunSim,
}) => {
  const buildPath = (
    points: Array<{ tick: number; availability: number }>,
    w: number,
    h: number,
  ) => {
    if (points.length === 0) return '';
    return points
      .map((p, idx) => {
        const x = 44 + (p.tick / Math.max(1, points.length - 1)) * (w - 64);
        const y = 16 + (1.0 - Math.max(0, Math.min(1, p.availability))) * (h - 46);
        return `${idx === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`;
      })
      .join(' ');
  };

  const buildLatPath = (
    points: Array<{ tick: number; p99_latency_ms: number }>,
    w: number,
    h: number,
  ) => {
    if (points.length === 0) return '';
    const maxLat = Math.max(800, ...points.map((p) => p.p99_latency_ms));
    return points
      .map((p, idx) => {
        const x = 44 + (p.tick / Math.max(1, points.length - 1)) * (w - 64);
        const y = 16 + (1.0 - p.p99_latency_ms / maxLat) * (h - 46);
        return `${idx === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`;
      })
      .join(' ');
  };

  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Counterfactual Chaos Twin Simulator</h2>
          <div style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
            Discrete-event cascade modeling of retry amplification, pool saturation, and timeout inversions
          </div>
        </div>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={onRunSim}>
          <Play size={14} /> Run Chaos Injection
        </button>
      </div>

      {/* Controls */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
          gap: 12,
          marginBottom: 16,
          padding: 12,
          border: '1px solid var(--border-hairline)',
          borderRadius: 4,
          background: 'var(--bg-canvas)',
        }}
      >
        <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12 }}>
          <span className="kpi-label">Target Service</span>
          <select
            className="select-field"
            value={targetService}
            onChange={(e) => onChangeTarget(e.target.value)}
          >
            {nodes.map((n) => (
              <option key={n.id} value={n.id}>
                {n.id} ({n.zone})
              </option>
            ))}
          </select>
        </label>

        <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12 }}>
          <span className="kpi-label">Fault Class</span>
          <select
            className="select-field"
            value={faultType}
            onChange={(e) => onChangeFaultType(e.target.value)}
          >
            <option value="pool_exhaustion">Pool Exhaustion</option>
            <option value="latency_spike">Latency Spike</option>
            <option value="packet_drop">Packet Drop</option>
            <option value="node_crash">Node Crash (Replica Loss)</option>
            <option value="retry_storm">Retry Storm</option>
          </select>
        </label>

        <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12 }}>
          <span className="kpi-label">Fault Severity ({Math.round(severity * 100)}%)</span>
          <input
            type="range"
            min={0.2}
            max={1.0}
            step={0.05}
            value={severity}
            onChange={(e) => onChangeSeverity(parseFloat(e.target.value))}
          />
        </label>

        <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12 }}>
          <span className="kpi-label">Traffic Load ({loadMultiplier.toFixed(1)}x)</span>
          <input
            type="range"
            min={0.8}
            max={2.6}
            step={0.2}
            value={loadMultiplier}
            onChange={(e) => onChangeLoad(parseFloat(e.target.value))}
          />
        </label>
      </div>

      {simResult ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div className="kpi-strip">
            <div className="panel" style={{ padding: 12 }}>
              <div className="kpi-label">Min Availability (Faulted)</div>
              <div className="kpi-value" style={{ color: 'var(--accent-vermilion)' }}>
                {(simResult.min_availability * 100).toFixed(1)}%
              </div>
            </div>
            <div className="panel" style={{ padding: 12 }}>
              <div className="kpi-label">Peak p99 Latency</div>
              <div className="kpi-value">{simResult.peak_p99_latency_ms.toFixed(0)} ms</div>
            </div>
            <div className="panel" style={{ padding: 12 }}>
              <div className="kpi-label">First Affected</div>
              <div className="kpi-value" style={{ fontSize: 16 }}>{simResult.first_affected_service || 'none'}</div>
            </div>
            <div className="panel" style={{ padding: 12 }}>
              <div className="kpi-label">SLO Status</div>
              <div className="kpi-value" style={{ fontSize: 16 }}>
                <span className={`badge ${simResult.slo_breached ? 'badge-critical' : 'badge-ok'}`}>
                  {simResult.slo_breached ? 'SLO BREACHED' : 'WITHIN SLO'}
                </span>
              </div>
            </div>
          </div>

          <div className="grid-2">
            {/* Seismograph Availability Chart */}
            <div style={{ border: '1px solid var(--border-hairline)', borderRadius: 4, padding: 12, background: 'var(--bg-canvas)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                <span className="kpi-label">
                  <Activity size={13} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                  Ingress Availability Seismograph (0..30 ticks)
                </span>
                <span className="mono" style={{ fontSize: 11 }}>
                  <span style={{ color: 'var(--accent-vermilion)' }}>--- Faulted</span>{' '}
                  {patchedSimResult && <span style={{ color: 'var(--accent-pine)', marginLeft: 8 }}>--- Patched</span>}
                </span>
              </div>
              <svg viewBox="0 0 560 210" width="100%" style={{ display: 'block' }}>
                {[0, 0.25, 0.5, 0.75, 1.0].map((v) => {
                  const y = 16 + (1.0 - v) * (210 - 46);
                  return (
                    <g key={v}>
                      <line x1={44} y1={y} x2={540} y2={y} stroke="var(--border-hairline)" strokeDasharray="3 3" />
                      <text x={6} y={y + 4} fontSize={10} fontFamily="IBM Plex Mono, monospace" fill="var(--ink-muted)">
                        {Math.round(v * 100)}%
                      </text>
                    </g>
                  );
                })}
                <path
                  d={buildPath(simResult.timeline, 560, 210)}
                  fill="none"
                  stroke="var(--accent-vermilion)"
                  strokeWidth={2.5}
                />
                {patchedSimResult && (
                  <path
                    d={buildPath(patchedSimResult.timeline, 560, 210)}
                    fill="none"
                    stroke="var(--accent-pine)"
                    strokeWidth={2.5}
                  />
                )}
              </svg>
            </div>

            {/* p99 Latency Seismograph */}
            <div style={{ border: '1px solid var(--border-hairline)', borderRadius: 4, padding: 12, background: 'var(--bg-canvas)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                <span className="kpi-label">End-to-End p99 Latency Curve (ms)</span>
                <span className="mono" style={{ fontSize: 11, color: 'var(--accent-cobalt)' }}>
                  Peak {simResult.peak_p99_latency_ms.toFixed(0)}ms
                </span>
              </div>
              <svg viewBox="0 0 560 210" width="100%" style={{ display: 'block' }}>
                {[0.25, 0.5, 0.75, 1.0].map((v) => {
                  const y = 16 + (1.0 - v) * (210 - 46);
                  return (
                    <line key={v} x1={44} y1={y} x2={540} y2={y} stroke="var(--border-hairline)" strokeDasharray="3 3" />
                  );
                })}
                <path
                  d={buildLatPath(simResult.timeline, 560, 210)}
                  fill="none"
                  stroke="var(--accent-cobalt)"
                  strokeWidth={2.5}
                />
                {patchedSimResult && (
                  <path
                    d={buildLatPath(patchedSimResult.timeline, 560, 210)}
                    fill="none"
                    stroke="var(--accent-pine)"
                    strokeWidth={2.2}
                    strokeDasharray="5 3"
                  />
                )}
              </svg>
            </div>
          </div>

          <div className="mono" style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
            Cascade Propagation Path: {simResult.cascaded_services.join(' -> ') || 'contained'}
          </div>
        </div>
      ) : (
        <div className="status-banner">Select a service and fault type above, then click Run Chaos Injection.</div>
      )}
    </div>
  );
};
