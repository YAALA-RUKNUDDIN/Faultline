import React, { useState } from 'react';
import { FileCode2, Image as ImageIcon, ShieldAlert, Terminal } from 'lucide-react';
import type { WorkspaceDetail } from '../types/domain';

interface Props {
  workspace: WorkspaceDetail;
}

export const ArtifactInspector: React.FC<Props> = ({ workspace }) => {
  const [subTab, setSubTab] = useState<'diagram' | 'iac' | 'telemetry' | 'threats'>('diagram');
  const [showOverlay, setShowOverlay] = useState(true);

  const bpNodes = workspace.topology.blueprint?.nodes || [];

  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Multimodal Artifact &amp; Sanitization Inspector</h2>
          <div style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
            Visual Blueprint extraction ({workspace.topology.blueprint?.extraction_method || 'n/a'}), IaC YAML, and untrusted log quarantine
          </div>
        </div>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          <button
            type="button"
            className={`btn ${subTab === 'diagram' ? 'btn-secondary' : ''}`}
            onClick={() => setSubTab('diagram')}
          >
            <ImageIcon size={14} /> Diagram PNG
          </button>
          <button
            type="button"
            className={`btn ${subTab === 'iac' ? 'btn-secondary' : ''}`}
            onClick={() => setSubTab('iac')}
          >
            <FileCode2 size={14} /> IaC &amp; Policy
          </button>
          <button
            type="button"
            className={`btn ${subTab === 'telemetry' ? 'btn-secondary' : ''}`}
            onClick={() => setSubTab('telemetry')}
          >
            <Terminal size={14} /> Telemetry Spans ({workspace.telemetry_sample.length})
          </button>
          <button
            type="button"
            className={`btn ${subTab === 'threats' ? 'btn-primary' : ''}`}
            onClick={() => setSubTab('threats')}
          >
            <ShieldAlert size={14} /> Quarantined Threats ({workspace.threats.length})
          </button>
        </div>
      </div>

      {subTab === 'diagram' && (
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 10, alignItems: 'center' }}>
            <span className="mono" style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
              Extracted {bpNodes.length} service bounding boxes via OpenCV + SVG structural verification
            </span>
            <label style={{ fontSize: 12.5, display: 'inline-flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={showOverlay}
                onChange={(e) => setShowOverlay(e.target.checked)}
              />
              Show OpenCV/SVG Bounding Boxes
            </label>
          </div>
          {workspace.diagram_png_url ? (
            <div style={{ position: 'relative', display: 'inline-block', maxWidth: '100%', border: '1px solid var(--border-hairline)', borderRadius: 4, overflow: 'hidden' }}>
              <img
                src={workspace.diagram_png_url}
                alt="Architecture blueprint diagram"
                style={{ display: 'block', maxWidth: '100%', height: 'auto' }}
              />
              {showOverlay && (
                <svg
                  viewBox="0 0 1040 560"
                  style={{
                    position: 'absolute',
                    inset: 0,
                    width: '100%',
                    height: '100%',
                    pointerEvents: 'none',
                  }}
                >
                  {bpNodes.map((n) =>
                    n.bbox ? (
                      <g key={n.id}>
                        <rect
                          x={n.bbox.x}
                          y={n.bbox.y}
                          width={n.bbox.width}
                          height={n.bbox.height}
                          fill="none"
                          stroke="#C93B24"
                          strokeWidth={2.5}
                          strokeDasharray="5 3"
                        />
                        <rect x={n.bbox.x} y={n.bbox.y - 16} width={116} height={16} fill="#C93B24" />
                        <text
                          x={n.bbox.x + 4}
                          y={n.bbox.y - 4}
                          fontSize={10}
                          fontFamily="IBM Plex Mono, monospace"
                          fill="#FFFFFF"
                        >
                          {n.id}
                        </text>
                      </g>
                    ) : null,
                  )}
                </svg>
              )}
            </div>
          ) : (
            <div className="status-banner">No PNG diagram uploaded for this workspace.</div>
          )}
        </div>
      )}

      {subTab === 'iac' && (
        <div className="grid-2">
          <div>
            <div className="kpi-label" style={{ marginBottom: 6 }}>Active IaC Manifest (docker-compose.yml)</div>
            <pre className="code-block">{workspace.iac_yaml}</pre>
          </div>
          <div>
            <div className="kpi-label" style={{ marginBottom: 6 }}>SLO &amp; Trust-Boundary Policy (policy.yaml)</div>
            <pre className="code-block">{workspace.policy_yaml}</pre>
          </div>
        </div>
      )}

      {subTab === 'telemetry' && (
        <div style={{ maxHeight: 340, overflow: 'auto' }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Time (ms)</th>
                <th>Service</th>
                <th>Target</th>
                <th>Status</th>
                <th>Duration</th>
                <th>Sanitized Log Message</th>
              </tr>
            </thead>
            <tbody>
              {workspace.telemetry_sample.map((sp) => (
                <tr key={sp.span_id}>
                  <td className="mono">{sp.timestamp_ms}</td>
                  <td className="mono">{sp.service}</td>
                  <td className="mono">{sp.target_service || '—'}</td>
                  <td>
                    <span className={`badge ${sp.is_error ? 'badge-critical' : 'badge-ok'}`}>
                      {sp.status_code}
                    </span>
                  </td>
                  <td className="mono">{sp.duration_ms.toFixed(1)}ms</td>
                  <td className="mono" style={{ fontSize: 11.5 }}>
                    {sp.sanitized && <span className="badge badge-warning" style={{ marginRight: 6 }}>SANITIZED</span>}
                    {sp.log_message}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {subTab === 'threats' && (
        <div>
          {workspace.threats.length === 0 ? (
            <div className="status-banner">No prompt-injection payloads detected in current workspace artifacts.</div>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Pattern</th>
                  <th>Severity</th>
                  <th>Location</th>
                  <th>Quarantined Excerpt</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {workspace.threats.map((t) => (
                  <tr key={t.id}>
                    <td className="mono">{t.pattern_name}</td>
                    <td>
                      <span className="badge badge-critical">{t.severity.toUpperCase()}</span>
                    </td>
                    <td className="mono">{t.location}</td>
                    <td className="mono" style={{ color: 'var(--accent-vermilion)' }}>
                      {t.quarantined_excerpt}
                    </td>
                    <td>
                      <span className="badge badge-ok">{t.sanitized_action}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
};
