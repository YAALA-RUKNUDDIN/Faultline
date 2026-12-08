import React, { useMemo, useState } from 'react';
import { ShieldAlert, Zap } from 'lucide-react';
import type { DependencyEdge, DriftReport, ServiceNode } from '../types/domain';

interface Props {
  driftReport: DriftReport | null;
  activeLayers: { blueprint: boolean; iac: boolean; runtime: boolean };
  onToggleLayer: (layer: 'blueprint' | 'iac' | 'runtime') => void;
  onQuickSimulate: (serviceId: string) => void;
}

const ZONE_X: Record<string, number> = {
  public: 95,
  dmz: 315,
  core: 565,
  vault: 815,
  external: 815,
};

const ZONE_LABEL_COLORS: Record<string, string> = {
  public: 'var(--accent-pine)',
  dmz: 'var(--accent-cobalt)',
  core: 'var(--ink-secondary)',
  vault: 'var(--accent-vermilion)',
};

export const TopologyCanvas: React.FC<Props> = ({
  driftReport,
  activeLayers,
  onToggleLayer,
  onQuickSimulate,
}) => {
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const visibleNodes = useMemo(() => {
    if (!driftReport) return [];
    return driftReport.merged_nodes.filter((n) =>
      n.layer_sources.some(
        (l) =>
          (l === 'blueprint' && activeLayers.blueprint) ||
          (l === 'iac' && activeLayers.iac) ||
          (l === 'runtime' && activeLayers.runtime),
      ),
    );
  }, [driftReport, activeLayers]);

  const visibleNodeIds = useMemo(() => new Set(visibleNodes.map((n) => n.id)), [visibleNodes]);

  const visibleEdges = useMemo(() => {
    if (!driftReport) return [];
    return driftReport.merged_edges.filter(
      (e) =>
        visibleNodeIds.has(e.source) &&
        visibleNodeIds.has(e.target) &&
        e.layer_sources.some(
          (l) =>
            (l === 'blueprint' && activeLayers.blueprint) ||
            (l === 'iac' && activeLayers.iac) ||
            (l === 'runtime' && activeLayers.runtime),
        ),
    );
  }, [driftReport, visibleNodeIds, activeLayers]);

  // Compute clean deterministic coordinates per trust-zone column
  const positions = useMemo(() => {
    const byZone: Record<string, ServiceNode[]> = {};
    visibleNodes.forEach((n) => {
      const z = n.zone || 'core';
      byZone[z] = byZone[z] || [];
      byZone[z].push(n);
    });
    const map: Record<string, { x: number; y: number }> = {};
    Object.entries(byZone).forEach(([zone, list]) => {
      const colX = ZONE_X[zone] ?? 565;
      const totalH = 380;
      const step = totalH / (list.length + 1);
      list.forEach((n, idx) => {
        map[n.id] = { x: colX, y: Math.round(44 + step * (idx + 1)) };
      });
    });
    return map;
  }, [visibleNodes]);

  const findingsByNode = useMemo(() => {
    const map: Record<string, number> = {};
    driftReport?.findings.forEach((f) => {
      f.affected_nodes.forEach((nid) => {
        map[nid] = (map[nid] || 0) + 1;
      });
    });
    return map;
  }, [driftReport]);

  const shadowEdgeSet = useMemo(() => {
    const set = new Set<string>();
    driftReport?.findings.forEach((f) => {
      if (f.category === 'shadow_dependency' || f.category === 'trust_boundary_violation') {
        f.affected_edges.forEach((e) => set.add(e));
      }
    });
    return set;
  }, [driftReport]);

  const selectedNode = visibleNodes.find((n) => n.id === selectedNodeId) || visibleNodes[0] || null;

  return (
    <div className="panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Three-Layer Drift Topology</h2>
          <div style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
            Cross-modal alignment across Blueprint Diagram, Declared IaC YAML, and Observed Runtime Spans
          </div>
        </div>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {(['blueprint', 'iac', 'runtime'] as const).map((layer) => (
            <button
              key={layer}
              type="button"
              onClick={() => onToggleLayer(layer)}
              className={`btn ${activeLayers[layer] ? 'btn-secondary' : ''}`}
              aria-pressed={activeLayers[layer]}
            >
              {layer.toUpperCase()}
            </button>
          ))}
        </div>
      </div>

      <div className="grid-3-2">
        <div
          style={{
            border: '1px solid var(--border-hairline)',
            borderRadius: 4,
            background: 'var(--bg-canvas)',
            overflowX: 'auto',
          }}
        >
          <svg viewBox="0 0 960 440" width="100%" style={{ minWidth: 680, display: 'block' }}>
            <defs>
              <marker id="arrow-normal" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
                <path d="M0,1 L7,4 L0,7 Z" fill="#1E4E79" />
              </marker>
              <marker id="arrow-shadow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
                <path d="M0,1 L7,4 L0,7 Z" fill="#C93B24" />
              </marker>
            </defs>

            {/* Zone columns */}
            {(['public', 'dmz', 'core', 'vault'] as const).map((zone, idx) => {
              const x = 18 + idx * 234;
              return (
                <g key={zone}>
                  <rect
                    x={x}
                    y={14}
                    width={216}
                    height={412}
                    fill="var(--bg-surface)"
                    stroke="var(--border-hairline)"
                    strokeDasharray="4 4"
                    rx={4}
                  />
                  <text
                    x={x + 12}
                    y={34}
                    fontSize={11}
                    fontWeight={700}
                    fontFamily="IBM Plex Mono, monospace"
                    fill={ZONE_LABEL_COLORS[zone]}
                  >
                    ZONE // {zone.toUpperCase()}
                  </text>
                </g>
              );
            })}

            {/* Edges */}
            {visibleEdges.map((edge: DependencyEdge) => {
              const p1 = positions[edge.source];
              const p2 = positions[edge.target];
              if (!p1 || !p2) return null;
              const edgeKey = `${edge.source}->${edge.target}`;
              const isShadow = shadowEdgeSet.has(edgeKey);
              const x1 = p1.x + 84;
              const y1 = p1.y;
              const x2 = p2.x - 84;
              const y2 = p2.y;
              return (
                <g key={edgeKey}>
                  <path
                    d={`M ${x1} ${y1} C ${(x1 + x2) / 2} ${y1}, ${(x1 + x2) / 2} ${y2}, ${x2} ${y2}`}
                    fill="none"
                    stroke={isShadow ? 'var(--accent-vermilion)' : 'var(--accent-cobalt)'}
                    strokeWidth={isShadow ? 2.6 : 1.8}
                    strokeDasharray={isShadow ? '6 4' : undefined}
                    markerEnd={isShadow ? 'url(#arrow-shadow)' : 'url(#arrow-normal)'}
                  />
                  {isShadow && (
                    <text
                      x={(x1 + x2) / 2}
                      y={(y1 + y2) / 2 - 8}
                      textAnchor="middle"
                      fontSize={10}
                      fontWeight={700}
                      fontFamily="IBM Plex Mono, monospace"
                      fill="var(--accent-vermilion)"
                    >
                      SHADOW / VIOLATION
                    </text>
                  )}
                </g>
              );
            })}

            {/* Nodes */}
            {visibleNodes.map((node) => {
              const pos = positions[node.id];
              if (!pos) return null;
              const driftCount = findingsByNode[node.id] || 0;
              const isSelected = selectedNode?.id === node.id;
              const inIac = node.layer_sources.includes('iac');
              return (
                <g
                  key={node.id}
                  role="button"
                  tabIndex={0}
                  aria-label={`Inspect service ${node.id} in ${node.zone} zone`}
                  transform={`translate(${pos.x - 84}, ${pos.y - 34})`}
                  style={{ cursor: 'pointer' }}
                  onClick={() => setSelectedNodeId(node.id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      setSelectedNodeId(node.id);
                    }
                  }}
                >
                  <rect
                    width={168}
                    height={68}
                    rx={4}
                    fill="var(--bg-surface)"
                    stroke={
                      isSelected
                        ? 'var(--accent-vermilion)'
                        : driftCount > 0
                          ? 'var(--accent-ochre)'
                          : 'var(--ink-primary)'
                    }
                    strokeWidth={isSelected ? 2.5 : 1.6}
                    strokeDasharray={!inIac ? '4 3' : undefined}
                  />
                  <rect
                    width={168}
                    height={5}
                    rx={2}
                    fill={ZONE_LABEL_COLORS[node.zone] || 'var(--ink-secondary)'}
                  />
                  <text
                    x={10}
                    y={26}
                    fontSize={12}
                    fontWeight={700}
                    fontFamily="IBM Plex Sans, sans-serif"
                    fill="var(--ink-primary)"
                  >
                    {node.id}
                  </text>
                  <text
                    x={10}
                    y={43}
                    fontSize={10}
                    fontFamily="IBM Plex Mono, monospace"
                    fill="var(--ink-secondary)"
                  >
                    rep:{node.replicas} to:{node.timeout_ms}ms ret:{node.retries}
                  </text>
                  <text
                    x={10}
                    y={58}
                    fontSize={9.5}
                    fontFamily="IBM Plex Mono, monospace"
                    fill={node.circuit_breaker ? 'var(--accent-pine)' : 'var(--accent-vermilion)'}
                  >
                    {node.circuit_breaker ? 'CB:ON' : 'CB:OFF'} | {node.layer_sources.join('+')}
                  </text>
                  {driftCount > 0 && (
                    <g transform="translate(142, 8)">
                      <rect width={20} height={16} rx={3} fill="var(--accent-vermilion)" />
                      <text
                        x={10}
                        y={12}
                        textAnchor="middle"
                        fontSize={10}
                        fontWeight={700}
                        fontFamily="IBM Plex Mono, monospace"
                        fill="#FFFFFF"
                      >
                        {driftCount}
                      </text>
                    </g>
                  )}
                </g>
              );
            })}
          </svg>
        </div>

        {/* Right rail: Node Inspector + Drift Findings List */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {selectedNode && (
            <div
              style={{
                border: '1px solid var(--border-hairline)',
                borderRadius: 4,
                padding: 12,
                background: 'var(--bg-canvas)',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                <strong style={{ fontFamily: 'var(--font-display)', fontSize: 15 }}>
                  {selectedNode.id}
                </strong>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => onQuickSimulate(selectedNode.id)}
                >
                  <Zap size={13} /> Inject Fault
                </button>
              </div>
              <div className="mono" style={{ fontSize: 12, marginTop: 8, color: 'var(--ink-secondary)' }}>
                Zone: {selectedNode.zone.toUpperCase()} | Replicas: {selectedNode.replicas} | Pool:{' '}
                {selectedNode.connection_pool} | Timeout: {selectedNode.timeout_ms}ms | Retries:{' '}
                {selectedNode.retries}
              </div>
              <div style={{ marginTop: 6, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {selectedNode.layer_sources.map((ls) => (
                  <span key={ls} className="badge badge-info">
                    {ls}
                  </span>
                ))}
                {!selectedNode.circuit_breaker && (
                  <span className="badge badge-warning">NO CIRCUIT BREAKER</span>
                )}
              </div>
            </div>
          )}

          <div style={{ maxHeight: 310, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div className="kpi-label">Detected Drift Findings ({driftReport?.findings.length ?? 0})</div>
            {driftReport?.findings.map((f) => (
              <div
                key={f.id}
                style={{
                  border: '1px solid var(--border-hairline)',
                  borderLeft: `3px solid ${
                    f.severity === 'critical'
                      ? 'var(--accent-vermilion)'
                      : 'var(--accent-ochre)'
                  }`,
                  borderRadius: 4,
                  padding: '8px 10px',
                  background: 'var(--bg-surface)',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6, alignItems: 'center' }}>
                  <span style={{ fontWeight: 600, fontSize: 12.5 }}>{f.title}</span>
                  <span
                    className={`badge ${
                      f.severity === 'critical' ? 'badge-critical' : 'badge-warning'
                    }`}
                  >
                    {f.category}
                  </span>
                </div>
                <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 4 }}>
                  {f.description}
                </div>
              </div>
            ))}
            {(!driftReport || driftReport.findings.length === 0) && (
              <div className="status-banner">
                <span>
                  <ShieldAlert size={14} style={{ verticalAlign: 'middle', marginRight: 6 }} />
                  Zero structural drift findings remaining.
                </span>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
