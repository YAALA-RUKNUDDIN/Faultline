"""Discrete-event Counterfactual Chaos Twin simulator (NetworkX + NumPy)."""

from collections import defaultdict

import networkx as nx
import numpy as np

from faultline.models.schemas import (
    DependencyEdge,
    FaultInjectionRequest,
    PolicyRule,
    ServiceNode,
    SimulationResult,
    SimulationTickPoint,
)


def simulate_chaos_twin(
    *,
    scenario_label: str,
    nodes: list[ServiceNode],
    edges: list[DependencyEdge],
    policy: PolicyRule,
    request: FaultInjectionRequest,
) -> SimulationResult:
    """Simulate fault propagation across ticks with retry amplification & circuit breakers.

    Processes services in reverse topological order (callees before callers) so faults
    originating in downstream dependencies propagate to callers with realistic temporal lag.
    """
    node_map = {n.id: n for n in nodes}
    g = nx.DiGraph()
    for n in nodes:
        g.add_node(n.id)
    for e in edges:
        if e.source in node_map and e.target in node_map:
            g.add_edge(e.source, e.target)

    # Topological order from ingress -> dependencies; reverse for dependency -> caller propagation
    if nx.is_directed_acyclic_graph(g):
        topo = list(nx.topological_sort(g))
    else:
        topo = sorted(node_map.keys(), key=lambda nid: g.in_degree(nid))
    eval_order = list(reversed(topo))
    min_in = min((g.in_degree(n) for n in topo), default=0)
    ingress_nodes = [n for n in topo if g.in_degree(n) == min_in] or topo[:1]

    total_ticks = request.total_ticks
    # Track per-service error rate across ticks for lag propagation (t-1 -> t)
    svc_err_history: dict[str, list[float]] = {nid: [0.0] * total_ticks for nid in node_map}
    svc_lat_history: dict[str, list[float]] = {nid: [22.0] * total_ticks for nid in node_map}
    cb_tripped: dict[str, bool] = {nid: False for nid in node_map}

    timeline: list[SimulationTickPoint] = []
    first_affected: str | None = None
    cascaded: list[str] = []

    for t in range(total_ticks):
        in_fault_window = request.start_tick <= t < (request.start_tick + request.duration_ticks)
        tick_errors: dict[str, float] = {}
        max_amp_observed = 1.0

        # Compute incoming load factor per service considering retries
        load_factor: dict[str, float] = {nid: request.load_multiplier for nid in node_map}
        for nid in topo:
            nd = node_map[nid]
            prev_err = svc_err_history[nid][t - 1] if t > 0 else 0.0
            eff_retries = 0 if (nd.circuit_breaker and cb_tripped[nid]) else (
                min(nd.retries, 1) if nd.circuit_breaker else nd.retries
            )
            retry_mult = 1.0 + eff_retries * min(1.0, prev_err * 1.4)
            max_amp_observed = max(max_amp_observed, retry_mult)
            for _, callee in g.out_edges(nid):
                load_factor[callee] = max(load_factor[callee], load_factor[nid] * retry_mult)

        for nid in eval_order:
            nd = node_map[nid]
            direct_fault = 0.0
            direct_latency_add = 0.0

            if in_fault_window and nid == request.target_service:
                if request.fault_type == "pool_exhaustion":
                    direct_fault = min(0.98, 0.55 + 0.43 * request.severity)
                    direct_latency_add = 950.0 * request.severity
                elif request.fault_type == "latency_spike":
                    direct_fault = min(0.90, 0.35 + 0.50 * request.severity)
                    direct_latency_add = 1350.0 * request.severity
                elif request.fault_type == "packet_drop":
                    direct_fault = min(0.95, 0.45 + 0.50 * request.severity)
                    direct_latency_add = 650.0 * request.severity
                elif request.fault_type == "node_crash":
                    effective_drop = request.severity / max(1, nd.replicas)
                    direct_fault = min(0.99, 0.25 + 0.74 * effective_drop)
                    direct_latency_add = 800.0 * effective_drop
                elif request.fault_type == "retry_storm":
                    direct_fault = min(0.92, 0.40 + 0.50 * request.severity)
                    direct_latency_add = 780.0 * request.severity

            # Callee propagation with 1-tick lag (or same-tick partial timeout inversion impact)
            propagated_err = 0.0
            callee_lat = 0.0
            callees = [v for _, v in g.out_edges(nid)]
            for callee in callees:
                # Downstream failure propagates upstream with 1-tick causal lag
                c_err_prev = svc_err_history[callee][t - 1] if t > 0 else 0.0
                c_err_curr = tick_errors.get(callee, 0.0)
                c_err = 0.90 * c_err_prev + 0.10 * c_err_curr
                c_node = node_map[callee]

                # Timeout inversion amplifies caller error when caller.timeout_ms <= callee.timeout_ms
                inv_mult = 1.18 if nd.timeout_ms <= c_node.timeout_ms else 0.90
                if nd.circuit_breaker:
                    # Circuit breaker sheds load once callee error exceeds 25%, capping cascade
                    if c_err > 0.25:
                        cb_tripped[nid] = True
                    if cb_tripped[nid]:
                        inv_mult *= 0.28

                propagated_err = max(propagated_err, min(0.96, c_err * inv_mult))
                callee_lat = max(callee_lat, svc_lat_history[callee][t - 1] if t > 0 else 25.0)

            # Pool saturation from retry-amplified load
            pool_ratio = (load_factor[nid] * 18.0) / max(1, nd.connection_pool * nd.replicas)
            pool_overload_err = max(0.0, min(0.65, (pool_ratio - 1.0) * 0.35))

            if nd.circuit_breaker and c_err_recovery(callees, svc_err_history, t):
                cb_tripped[nid] = False

            svc_err = min(0.99, max(direct_fault, propagated_err * 0.92 + pool_overload_err))
            base_lat = 20.0 + 8.0 * len(callees)
            svc_lat = base_lat + direct_latency_add + (0.45 * callee_lat * (1.0 if not cb_tripped[nid] else 0.2))
            if svc_err > 0.15 and not cb_tripped[nid]:
                svc_lat += min(1100.0, svc_err * 620.0)

            svc_err_history[nid][t] = round(svc_err, 4)
            svc_lat_history[nid][t] = round(svc_lat, 2)
            tick_errors[nid] = round(svc_err, 4)

            if svc_err >= 0.15:
                if first_affected is None:
                    first_affected = nid
                if nid not in cascaded:
                    cascaded.append(nid)

        ingress_err = float(np.mean([tick_errors[n] for n in ingress_nodes])) if ingress_nodes else 0.0
        ingress_p99 = float(np.max([svc_lat_history[n][t] for n in ingress_nodes])) if ingress_nodes else 25.0
        availability = round(max(0.0, min(1.0, 1.0 - ingress_err)), 4)

        timeline.append(
            SimulationTickPoint(
                tick=t,
                availability=availability,
                p99_latency_ms=round(ingress_p99, 2),
                total_error_rate=round(ingress_err, 4),
                retry_amplification_observed=round(max_amp_observed, 2),
                service_errors=tick_errors,
            )
        )

    avail_vals = [p.availability for p in timeline]
    min_avail = float(min(avail_vals)) if avail_vals else 1.0
    mean_avail = float(np.mean(avail_vals)) if avail_vals else 1.0
    peak_lat = float(max((p.p99_latency_ms for p in timeline), default=0.0))
    slo_breached = min_avail < policy.slo_target_availability or peak_lat > policy.max_p99_latency_ms

    return SimulationResult(
        scenario_label=scenario_label,
        request=request,
        timeline=timeline,
        min_availability=round(min_avail, 4),
        mean_availability=round(mean_avail, 4),
        peak_p99_latency_ms=round(peak_lat, 2),
        first_affected_service=first_affected,
        cascaded_services=cascaded,
        slo_breached=slo_breached,
    )


def c_err_recovery(callees: list[str], history: dict[str, list[float]], tick: int) -> bool:
    if tick == 0 or not callees:
        return True
    return all(history[c][tick - 1] < 0.08 for c in callees)


def score_counterfactual_fit(
    *,
    observed_series: dict[str, list[float]],
    observed_onset_order: list[str],
    sim_result: SimulationResult,
) -> tuple[float, float]:
    """Measure how well a Chaos Twin counterfactual reproduces observed telemetry.

    Returns (counterfactual_fit_score, onset_order_match) in [0.0, 1.0].
    """
    sim_series: dict[str, list[float]] = defaultdict(list)
    for point in sim_result.timeline:
        for svc, err in point.service_errors.items():
            sim_series[svc].append(err)

    common_services = [s for s in observed_series if s in sim_series]
    if not common_services:
        return 0.0, 0.0

    # 1. Per-service temporal cosine similarity across overlapping ticks
    cos_scores: list[float] = []
    for svc in common_services:
        obs = np.array(observed_series[svc], dtype=float)
        sim = np.array(sim_series[svc][: len(obs)], dtype=float)
        if len(sim) < len(obs):
            sim = np.pad(sim, (0, len(obs) - len(sim)))
        norm_o = np.linalg.norm(obs)
        norm_s = np.linalg.norm(sim)
        if norm_o == 0 and norm_s == 0:
            cos_scores.append(1.0)
        elif norm_o == 0 or norm_s == 0:
            cos_scores.append(0.0)
        else:
            cos_scores.append(float(np.dot(obs, sim) / (norm_o * norm_s)))

    temporal_sim = float(np.mean(cos_scores)) if cos_scores else 0.0

    # 2. Onset order agreement: first affected service & cascade prefix
    sim_onsets: list[tuple[int, str]] = []
    for svc, vals in sim_series.items():
        idx = next((i for i, v in enumerate(vals) if v >= 0.15), None)
        if idx is not None:
            sim_onsets.append((idx, svc))
    sim_onsets.sort()
    sim_order = [s for _, s in sim_onsets]

    if not observed_onset_order or not sim_order:
        onset_match = 0.0
    else:
        first_match = 1.0 if observed_onset_order[0] == sim_order[0] else 0.0
        # Kendall-style pairwise order check on shared failing services
        shared = [s for s in observed_onset_order if s in sim_order]
        if len(shared) >= 2:
            obs_pos = {s: i for i, s in enumerate(observed_onset_order)}
            sim_pos = {s: i for i, s in enumerate(sim_order)}
            concordant = 0
            total_pairs = 0
            for i in range(len(shared)):
                for j in range(i + 1, len(shared)):
                    a, b = shared[i], shared[j]
                    total_pairs += 1
                    if (obs_pos[a] < obs_pos[b]) == (sim_pos[a] < sim_pos[b]):
                        concordant += 1
            pair_score = concordant / max(1, total_pairs)
        else:
            pair_score = first_match
        onset_match = round(0.6 * first_match + 0.4 * pair_score, 4)

    fit_score = round(max(0.0, min(1.0, 0.55 * temporal_sim + 0.45 * onset_match)), 4)
    return fit_score, onset_match
