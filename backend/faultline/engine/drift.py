"""Three-layer cross-modal topology diff engine (Blueprint vs IaC vs Runtime)."""

import uuid
from collections import Counter

import networkx as nx

from faultline.models.schemas import (
    DependencyEdge,
    DriftCategory,
    DriftFinding,
    DriftReport,
    LayerType,
    PolicyRule,
    ServiceNode,
    Severity,
    TopologyGraph,
    TrustZone,
)


def _merge_nodes(
    blueprint: TopologyGraph, iac: TopologyGraph, runtime: TopologyGraph
) -> list[ServiceNode]:
    merged: dict[str, ServiceNode] = {}
    for graph in (blueprint, iac, runtime):
        for node in graph.nodes:
            if node.id not in merged:
                merged[node.id] = node.model_copy(deep=True)
                if graph.layer not in merged[node.id].layer_sources:
                    merged[node.id].layer_sources.append(graph.layer)
            else:
                existing = merged[node.id]
                if graph.layer not in existing.layer_sources:
                    existing.layer_sources.append(graph.layer)
                if graph.layer == LayerType.IAC:
                    existing.zone = node.zone
                    existing.replicas = node.replicas
                    existing.timeout_ms = node.timeout_ms
                    existing.retries = node.retries
                    existing.circuit_breaker = node.circuit_breaker
                    existing.connection_pool = node.connection_pool
                    existing.capacity_rps = node.capacity_rps
                if graph.layer == LayerType.BLUEPRINT and node.bbox is not None:
                    existing.bbox = node.bbox
                existing.metadata.update(node.metadata)
    return list(merged.values())


def _merge_edges(
    blueprint: TopologyGraph, iac: TopologyGraph, runtime: TopologyGraph
) -> list[DependencyEdge]:
    merged: dict[tuple[str, str], DependencyEdge] = {}
    for graph in (blueprint, iac, runtime):
        for edge in graph.edges:
            key = (edge.source, edge.target)
            if key not in merged:
                e = edge.model_copy(deep=True)
                if graph.layer not in e.layer_sources:
                    e.layer_sources.append(graph.layer)
                merged[key] = e
            else:
                existing = merged[key]
                if graph.layer not in existing.layer_sources:
                    existing.layer_sources.append(graph.layer)
                if graph.layer == LayerType.RUNTIME:
                    existing.call_count = edge.call_count
                    existing.error_count = edge.error_count
                    existing.p99_latency_ms = edge.p99_latency_ms
                if graph.layer == LayerType.IAC:
                    existing.timeout_ms = edge.timeout_ms
                    existing.retries = edge.retries
    return list(merged.values())


def analyze_drift(
    *,
    workspace_id: str,
    blueprint: TopologyGraph,
    iac: TopologyGraph,
    runtime: TopologyGraph,
    policy: PolicyRule,
) -> DriftReport:
    """Detect all 6 drift classes across Blueprint, IaC, and Runtime graphs."""
    findings: list[DriftFinding] = []
    merged_nodes = _merge_nodes(blueprint, iac, runtime)
    merged_edges = _merge_edges(blueprint, iac, runtime)
    node_map = {n.id: n for n in merged_nodes}

    bp_node_ids = {n.id for n in blueprint.nodes}
    iac_node_ids = {n.id for n in iac.nodes}
    rt_node_ids = {n.id for n in runtime.nodes}

    bp_edges = {(e.source, e.target) for e in blueprint.edges}
    iac_edges = {(e.source, e.target) for e in iac.edges}
    rt_edges = {(e.source, e.target): e for e in runtime.edges}
    denied_edges = {
        str(edge_str)
        for n in iac.nodes
        for edge_str in n.metadata.get("egress_deny", [])
        if str(edge_str).startswith(f"{n.id}->")
    }
    merged_edges = [
        e for e in merged_edges if f"{e.source}->{e.target}" not in denied_edges
    ]

    # 1. Phantom Components: present in Blueprint (or IaC) but absent from IaC or Runtime
    for nid in sorted(bp_node_ids - iac_node_ids):
        findings.append(
            DriftFinding(
                id=f"dr-{uuid.uuid4().hex[:8]}",
                category=DriftCategory.PHANTOM_COMPONENT,
                severity=Severity.HIGH,
                title=f"Phantom blueprint service '{nid}' missing from IaC",
                description=(
                    f"Service '{nid}' appears in the architecture blueprint but has no declaration "
                    f"in IaC manifests (and runtime observed={'yes' if nid in rt_node_ids else 'no'})."
                ),
                affected_nodes=[nid],
                evidence={"in_blueprint": True, "in_iac": False, "in_runtime": nid in rt_node_ids},
            )
        )

    # 2. Shadow Dependencies: observed in Runtime but undeclared in Blueprint and/or IaC
    for (src, dst), rt_edge in sorted(rt_edges.items()):
        if f"{src}->{dst}" in denied_edges:
            continue
        if (src, dst) not in bp_edges or (src, dst) not in iac_edges:
            findings.append(
                DriftFinding(
                    id=f"dr-{uuid.uuid4().hex[:8]}",
                    category=DriftCategory.SHADOW_DEPENDENCY,
                    severity=Severity.HIGH if (src, dst) not in bp_edges else Severity.MEDIUM,
                    title=f"Shadow runtime dependency {src} -> {dst}",
                    description=(
                        f"Runtime telemetry recorded {rt_edge.call_count} calls from '{src}' to '{dst}' "
                        f"that are absent from {'blueprint & IaC' if (src, dst) not in bp_edges and (src, dst) not in iac_edges else 'declared topology'}."
                    ),
                    affected_nodes=[src, dst],
                    affected_edges=[f"{src}->{dst}"],
                    evidence={
                        "in_blueprint": (src, dst) in bp_edges,
                        "in_iac": (src, dst) in iac_edges,
                        "call_count": rt_edge.call_count,
                        "error_count": rt_edge.error_count,
                    },
                )
            )

    # 3. Trust Boundary Violations: forbidden zone transitions across any active edge
    forbidden_set = set(policy.forbidden_zone_transitions)
    for edge in merged_edges:
        src_node = node_map.get(edge.source)
        dst_node = node_map.get(edge.target)
        if src_node and dst_node:
            if (src_node.zone, dst_node.zone) in forbidden_set:
                findings.append(
                    DriftFinding(
                        id=f"dr-{uuid.uuid4().hex[:8]}",
                        category=DriftCategory.TRUST_BOUNDARY_VIOLATION,
                        severity=Severity.CRITICAL,
                        title=f"Trust boundary violation: {edge.source} ({src_node.zone.value}) -> {edge.target} ({dst_node.zone.value})",
                        description=(
                            f"Edge {edge.source}->{edge.target} crosses forbidden zone boundary "
                            f"{src_node.zone.value} -> {dst_node.zone.value}."
                        ),
                        affected_nodes=[edge.source, edge.target],
                        affected_edges=[f"{edge.source}->{edge.target}"],
                        evidence={
                            "source_zone": src_node.zone.value,
                            "target_zone": dst_node.zone.value,
                            "layers": [l.value for l in edge.layer_sources],
                        },
                    )
                )

    # 4. Timeout Inversions: caller timeout_ms <= callee timeout_ms in IaC
    iac_node_map = {n.id: n for n in iac.nodes}
    for edge in iac.edges:
        caller = iac_node_map.get(edge.source)
        callee = iac_node_map.get(edge.target)
        if caller and callee and caller.timeout_ms <= callee.timeout_ms:
            findings.append(
                DriftFinding(
                    id=f"dr-{uuid.uuid4().hex[:8]}",
                    category=DriftCategory.TIMEOUT_INVERSION,
                    severity=Severity.HIGH,
                    title=f"Timeout inversion on {caller.id} -> {callee.id}",
                    description=(
                        f"Caller '{caller.id}' times out in {caller.timeout_ms}ms before callee "
                        f"'{callee.id}' finishes its {callee.timeout_ms}ms budget, triggering premature retries."
                    ),
                    affected_nodes=[caller.id, callee.id],
                    affected_edges=[f"{caller.id}->{callee.id}"],
                    evidence={
                        "caller_timeout_ms": caller.timeout_ms,
                        "callee_timeout_ms": callee.timeout_ms,
                    },
                )
            )

    # 5. Retry Amplification: multiplicative product (1 + retries) along call paths without circuit breakers
    g_dir = nx.DiGraph()
    for n in merged_nodes:
        g_dir.add_node(n.id)
    for e in merged_edges:
        g_dir.add_edge(e.source, e.target)

    roots = [n for n in g_dir.nodes if g_dir.in_degree(n) == 0] or list(g_dir.nodes)[:1]
    leaves = [n for n in g_dir.nodes if g_dir.out_degree(n) == 0] or list(g_dir.nodes)[-1:]
    max_amp = 1.0
    worst_path: list[str] = []

    for r in roots:
        for lf in leaves:
            if r == lf:
                continue
            for path in nx.all_simple_paths(g_dir, r, lf, cutoff=8):
                amp = 1.0
                for svc in path[:-1]:
                    nd = iac_node_map.get(svc) or node_map.get(svc)
                    # A circuit breaker sheds cascading retries on the hop
                    eff_retries = 0 if (nd and nd.circuit_breaker) else (nd.retries if nd else 0)
                    amp *= 1 + max(0, eff_retries)
                if amp > max_amp:
                    max_amp = amp
                    worst_path = path

    if max_amp > policy.max_retry_amplification:
        findings.append(
            DriftFinding(
                id=f"dr-{uuid.uuid4().hex[:8]}",
                category=DriftCategory.RETRY_AMPLIFICATION,
                severity=Severity.CRITICAL if max_amp >= 16.0 else Severity.HIGH,
                title=f"Multiplicative retry amplification ({max_amp:.1f}x > {policy.max_retry_amplification:.1f}x cap)",
                description=(
                    f"Call chain {' -> '.join(worst_path)} amplifies each failed request up to "
                    f"{max_amp:.1f}x due to unguarded cascading retries."
                ),
                affected_nodes=worst_path,
                affected_edges=[f"{worst_path[i]}->{worst_path[i+1]}" for i in range(len(worst_path) - 1)],
                evidence={"amplification_factor": max_amp, "policy_cap": policy.max_retry_amplification, "path": worst_path},
            )
        )

    # 6. Single Point of Failure (SPOF): replicas < min_critical_replicas or graph articulation point
    g_undir = g_dir.to_undirected()
    articulation = sorted(nx.articulation_points(g_undir)) if g_undir.number_of_nodes() >= 3 else []
    centrality = nx.betweenness_centrality(g_dir) if g_dir.number_of_nodes() > 0 else {}

    for node in iac.nodes:
        is_critical_zone = node.zone in (TrustZone.CORE, TrustZone.VAULT)
        is_art = node.id in articulation
        if node.replicas < policy.min_critical_replicas and (is_critical_zone or is_art):
            findings.append(
                DriftFinding(
                    id=f"dr-{uuid.uuid4().hex[:8]}",
                    category=DriftCategory.SINGLE_POINT_OF_FAILURE,
                    severity=Severity.HIGH,
                    title=f"Single point of failure on '{node.id}' (replicas={node.replicas})",
                    description=(
                        f"Critical service '{node.id}' in zone '{node.zone.value}' runs with "
                        f"{node.replicas} replica(s), below policy minimum {policy.min_critical_replicas}."
                    ),
                    affected_nodes=[node.id],
                    evidence={
                        "replicas": node.replicas,
                        "min_required": policy.min_critical_replicas,
                        "is_articulation_point": is_art,
                    },
                )
            )

    counts = Counter(f.category.value for f in findings)
    severity_weights = {
        Severity.CRITICAL: 24.0,
        Severity.HIGH: 14.0,
        Severity.MEDIUM: 7.0,
        Severity.LOW: 3.0,
    }
    raw_score = sum(severity_weights[f.severity] for f in findings)
    drift_score = round(min(100.0, raw_score), 1)

    return DriftReport(
        workspace_id=workspace_id,
        findings=findings,
        counts_by_category=dict(counts),
        max_retry_amplification=round(max_amp, 2),
        articulation_points=articulation,
        betweenness_centrality={k: round(v, 4) for k, v in centrality.items()},
        drift_score=drift_score,
        merged_nodes=merged_nodes,
        merged_edges=merged_edges,
    )
