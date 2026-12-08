"""Lag-aware spatio-temporal causal graph and backward root-cause attribution (AgentTrace-inspired)."""

from collections import defaultdict

import networkx as nx
import numpy as np

from faultline.models.schemas import (
    CausalEdge,
    CausalNodeMetric,
    CausalReport,
    DependencyEdge,
    TelemetrySpan,
)


def run_causal_rca(
    *,
    workspace_id: str,
    spans: list[TelemetrySpan],
    edges: list[DependencyEdge],
    total_ticks: int = 30,
) -> CausalReport:
    """Reconstruct lag-aware causal graph from distributed spans and score root causes.

    Addresses the spatio-temporal lag trap where downstream gateways accumulate higher raw
    error counts via retries even though an upstream service failed first.
    """
    if not spans:
        return CausalReport(workspace_id=workspace_id)

    svc_spans: dict[str, list[TelemetrySpan]] = defaultdict(list)
    for sp in spans:
        svc_spans[sp.service].append(sp)

    min_ts = min(sp.timestamp_ms for sp in spans)
    # Determine tick resolution (1000ms ticks by default, or scaled to span range)
    max_ts = max(sp.timestamp_ms for sp in spans)
    span_range = max(1, max_ts - min_ts)
    tick_ms = 1000.0 if span_range >= 5000 else max(100.0, span_range / max(1, total_ticks))

    observed_series: dict[str, list[float]] = {}
    first_error_ms: dict[str, int | None] = {}
    onset_ticks: dict[str, int | None] = {}

    for svc, s_list in svc_spans.items():
        tick_errs = [0] * total_ticks
        tick_tot = [0] * total_ticks
        err_timestamps: list[int] = []
        for sp in s_list:
            t_idx = min(total_ticks - 1, max(0, int((sp.timestamp_ms - min_ts) / tick_ms)))
            tick_tot[t_idx] += 1
            if sp.is_error:
                tick_errs[t_idx] += 1
                err_timestamps.append(sp.timestamp_ms)

        rates = [
            round(tick_errs[t] / tick_tot[t], 4) if tick_tot[t] > 0 else 0.0
            for t in range(total_ticks)
        ]
        observed_series[svc] = rates
        first_error_ms[svc] = min(err_timestamps) if err_timestamps else None
        onset_ticks[svc] = next((t for t, r in enumerate(rates) if r >= 0.2), None)

    # Build directed dependency graph (caller -> callee)
    dep_graph = nx.DiGraph()
    for svc in svc_spans:
        dep_graph.add_node(svc)
    for e in edges:
        dep_graph.add_edge(e.source, e.target)

    # Compute causal edges: if caller depends on callee and callee fails BEFORE or WITH caller
    # (propagating failure backward along dependency edge: callee -> caller)
    causal_edges: list[CausalEdge] = []
    for e in edges:
        caller, callee = e.source, e.target
        t_caller = first_error_ms.get(caller)
        t_callee = first_error_ms.get(callee)
        if t_caller is not None and t_callee is not None:
            lag = float(t_caller - t_callee)  # positive means callee failed earlier than caller
            temporal_valid = lag >= -50.0  # allow tiny clock skew tolerance
            weight = 1.0 / (1.0 + max(0.0, lag) / 1000.0) if temporal_valid else 0.1
            causal_edges.append(
                CausalEdge(
                    source=callee,
                    target=caller,
                    lag_ms=round(lag, 1),
                    causal_weight=round(weight, 4),
                    temporal_valid=temporal_valid,
                )
            )

    # Determine earliest error timestamp among all failing services
    valid_error_times = [t for t in first_error_ms.values() if t is not None]
    earliest_err = min(valid_error_times) if valid_error_times else 0
    latest_err = max(valid_error_times) if valid_error_times else 1
    err_window = max(1.0, float(latest_err - earliest_err))

    # Build propagation graph (causal direction: callee -> caller)
    causal_dag = nx.DiGraph()
    for svc in svc_spans:
        causal_dag.add_node(svc)
    for ce in causal_edges:
        if ce.temporal_valid:
            causal_dag.add_edge(ce.source, ce.target, weight=ce.causal_weight)

    candidates: list[CausalNodeMetric] = []
    for svc, s_list in svc_spans.items():
        err_count = sum(1 for s in s_list if s.is_error)
        tot = len(s_list)
        err_rate = err_count / max(1, tot)
        durations = [s.duration_ms for s in s_list]
        p99 = float(np.percentile(durations, 99)) if durations else 0.0
        peak_pool = max((s.pool_utilization for s in s_list), default=0.0)
        t_first = first_error_ms[svc]

        if t_first is None or err_count == 0:
            score = 0.0
        else:
            # Temporal earliness: 1.0 for earliest service, decays as onset lags
            earliness = 1.0 - ((t_first - earliest_err) / err_window) * 0.75
            # Upstream origin boost: services that have NO failing upstream dependencies (causal predecessors)
            failing_callees = [
                callee
                for _, callee in dep_graph.out_edges(svc)
                if callee != svc
                and first_error_ms.get(callee) is not None
                and first_error_ms[callee] <= t_first + 50  # type: ignore[operator]
            ]
            origin_purity = 1.0 if not failing_callees else 0.35 / len(failing_callees)
            # Resource exhaustion + causal reachability
            downstream_affected = len(nx.descendants(causal_dag, svc)) if svc in causal_dag else 0
            reach_boost = min(1.0, downstream_affected / max(1, len(svc_spans) - 1))
            # Penalize pure retry amplification symptoms at edge/ingress
            avg_retries = sum(s.retry_attempt for s in s_list if s.is_error) / max(1, err_count)
            retry_symptom_penalty = 0.12 * min(2.0, avg_retries) if failing_callees else 0.0

            score = (
                0.38 * earliness
                + 0.30 * origin_purity
                + 0.18 * peak_pool
                + 0.14 * reach_boost
                + 0.10 * err_rate
                - retry_symptom_penalty
            )
            score = max(0.0, min(1.0, score))

        candidates.append(
            CausalNodeMetric(
                service=svc,
                onset_tick=onset_ticks[svc],
                first_error_ms=t_first,
                error_count=err_count,
                total_spans=tot,
                error_rate=round(err_rate, 4),
                p99_latency_ms=round(p99, 2),
                peak_pool_utilization=round(peak_pool, 3),
                root_cause_score=round(score, 4),
                role="healthy",
            )
        )

    candidates.sort(key=lambda c: c.root_cause_score, reverse=True)
    primary = candidates[0].service if candidates and candidates[0].root_cause_score > 0 else None

    naive_sorted = sorted(candidates, key=lambda c: c.error_count, reverse=True)
    naive_pick = naive_sorted[0].service if naive_sorted and naive_sorted[0].error_count > 0 else None

    for idx, c in enumerate(candidates):
        if c.error_count == 0:
            c.role = "healthy"
        elif idx == 0:
            c.role = "root_cause"
        elif c.service == naive_pick and c.service != primary:
            c.role = "symptom_hub"
        else:
            c.role = "propagator"

    return CausalReport(
        workspace_id=workspace_id,
        ranked_candidates=candidates,
        causal_edges=causal_edges,
        primary_root_cause=primary,
        naive_error_count_pick=naive_pick,
        lag_trap_avoided=bool(primary and naive_pick and primary != naive_pick),
        observed_error_series=observed_series,
    )
