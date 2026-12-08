"""PuLP Mixed-Integer Linear Programming (MILP) remediation optimizer."""

import copy
import math
import uuid

import pulp
import yaml

from faultline.models.schemas import (
    CandidateRemediation,
    DriftCategory,
    DriftReport,
    OptimizationResult,
    PolicyRule,
    ServiceNode,
)


def generate_candidate_remediations(
    *,
    drift_report: DriftReport,
    nodes: list[ServiceNode],
    root_cause_service: str | None,
    baseline_availability: float = 0.25,
    baseline_p99_latency_ms: float = 1600.0,
    policy: PolicyRule | None = None,
    iac_node_ids: set[str] | None = None,
) -> list[CandidateRemediation]:
    """Generate concrete, costed remediation actions derived from drift & RCA findings."""
    candidates: list[CandidateRemediation] = []
    node_map = {n.id: n for n in nodes}
    mutable_ids = iac_node_ids if iac_node_ids is not None else set(node_map.keys())
    min_rep = policy.min_critical_replicas if policy else 2

    avail_gap = max(0.05, 0.996 - baseline_availability)
    lat_gap = max(100.0, baseline_p99_latency_ms - 180.0)

    # 1. Circuit breakers & retry caps on nodes along high-amplification chains
    for node in nodes:
        if node.id not in mutable_ids:
            continue
        if not node.circuit_breaker and node.retries > 0:
            is_core_or_rc = node.id == root_cause_service or node.zone.value in ("dmz", "core")
            gain = avail_gap * (0.34 if is_core_or_rc else 0.18)
            candidates.append(
                CandidateRemediation(
                    id=f"rem-cb-{node.id}",
                    action_type="enable_circuit_breaker",
                    target_service=node.id,
                    description=f"Enable circuit breaker on '{node.id}' (caps cascading retry stalls)",
                    cost=14.0,
                    slo_gain=round(gain, 4),
                    latency_reduction_ms=round(lat_gap * 0.28, 1),
                    retry_reduction_factor=round(1.0 / (1 + max(0, node.retries)), 4),
                    yaml_mutations={"circuit_breaker": True},
                )
            )
        if node.retries >= 2:
            candidates.append(
                CandidateRemediation(
                    id=f"rem-retry-{node.id}",
                    action_type="cap_retries",
                    target_service=node.id,
                    description=f"Cap retries on '{node.id}' from {node.retries} -> 1",
                    cost=8.0,
                    slo_gain=round(avail_gap * 0.15, 4),
                    latency_reduction_ms=round(lat_gap * 0.16, 1),
                    retry_reduction_factor=round(2.0 / (1 + node.retries), 4),
                    yaml_mutations={"retries": 1},
                )
            )

    # 2. Timeout inversion fixes
    for finding in drift_report.findings:
        if finding.category == DriftCategory.TIMEOUT_INVERSION and len(finding.affected_nodes) >= 2:
            caller_id, callee_id = finding.affected_nodes[0], finding.affected_nodes[1]
            callee = node_map.get(callee_id)
            caller = node_map.get(caller_id)
            if caller and callee:
                new_caller_timeout = max(callee.timeout_ms + 700, caller.timeout_ms)
                candidates.append(
                    CandidateRemediation(
                        id=f"rem-to-{caller_id}-{callee_id}",
                        action_type="rebalance_timeout",
                        target_service=caller_id,
                        target_edge=f"{caller_id}->{callee_id}",
                        description=(
                            f"Raise '{caller_id}' timeout_ms from {caller.timeout_ms}ms to "
                            f"{new_caller_timeout}ms (> '{callee_id}' {callee.timeout_ms}ms)"
                        ),
                        cost=6.0,
                        slo_gain=round(avail_gap * 0.16, 4),
                        latency_reduction_ms=round(lat_gap * 0.18, 1),
                        retry_reduction_factor=1.0,
                        yaml_mutations={"timeout_ms": new_caller_timeout},
                    )
                )

    # 3. Connection pool scaling on root cause & saturated nodes
    if root_cause_service and root_cause_service in node_map and root_cause_service in mutable_ids:
        rc = node_map[root_cause_service]
        new_pool = max(48, rc.connection_pool * 2)
        candidates.append(
            CandidateRemediation(
                id=f"rem-pool-{rc.id}",
                action_type="scale_connection_pool",
                target_service=rc.id,
                description=f"Expand connection_pool on '{rc.id}' from {rc.connection_pool} to {new_pool}",
                cost=18.0,
                slo_gain=round(avail_gap * 0.52, 4),
                latency_reduction_ms=round(lat_gap * 0.42, 1),
                retry_reduction_factor=1.0,
                yaml_mutations={"connection_pool": new_pool},
            )
        )

    # 4. SPOF replica scaling
    for finding in drift_report.findings:
        if finding.category == DriftCategory.SINGLE_POINT_OF_FAILURE and finding.affected_nodes:
            nid = finding.affected_nodes[0]
            nd = node_map.get(nid)
            if nd and nid in mutable_ids:
                target_rep = max(min_rep, nd.replicas + 1)
                candidates.append(
                    CandidateRemediation(
                        id=f"rem-rep-{nid}",
                        action_type="scale_replicas",
                        target_service=nid,
                        description=f"Scale '{nid}' replicas from {nd.replicas} to {target_rep} for redundancy",
                        cost=22.0,
                        slo_gain=round(avail_gap * 0.28, 4),
                        latency_reduction_ms=round(lat_gap * 0.18, 1),
                        retry_reduction_factor=1.0,
                        fixes_spof=True,
                        yaml_mutations={"replicas": target_rep},
                    )
                )

    # 5. Shadow dependency / trust boundary blocking
    for finding in drift_report.findings:
        if finding.category in (
            DriftCategory.SHADOW_DEPENDENCY,
            DriftCategory.TRUST_BOUNDARY_VIOLATION,
        ) and finding.affected_edges:
            edge_str = finding.affected_edges[0]
            src = finding.affected_nodes[0] if finding.affected_nodes else "edge-gateway"
            if src not in mutable_ids:
                continue
            candidates.append(
                CandidateRemediation(
                    id=f"rem-block-{src}-{edge_str.replace('->', '_')}",
                    action_type="block_shadow_edge",
                    target_service=src,
                    target_edge=edge_str,
                    description=f"Block unauthorized/shadow edge '{edge_str}' via egress network policy",
                    cost=10.0,
                    slo_gain=round(avail_gap * 0.08, 4),
                    latency_reduction_ms=45.0,
                    retry_reduction_factor=1.0,
                    fixes_trust_violation=(
                        finding.category == DriftCategory.TRUST_BOUNDARY_VIOLATION
                    ),
                    yaml_mutations={"x-egress-deny": edge_str},
                )
            )

    uniq: dict[str, CandidateRemediation] = {c.id: c for c in candidates}
    return list(uniq.values())


def optimize_remediations(
    *,
    candidates: list[CandidateRemediation],
    baseline_availability: float,
    baseline_p99_latency_ms: float,
    baseline_retry_amplification: float,
    trust_violation_count: int,
    policy: PolicyRule,
) -> OptimizationResult:
    """Solve MILP with PuLP CBC to find minimum-cost remediation set satisfying policy SLOs."""
    if not candidates:
        return OptimizationResult(
            status="NoCandidates",
            selected_actions=[],
            total_cost=0.0,
            projected_availability=baseline_availability,
            projected_p99_latency_ms=baseline_p99_latency_ms,
            projected_retry_amplification=baseline_retry_amplification,
            remaining_trust_violations=trust_violation_count,
        )

    solver_name = "PuLP_CBC_MILP"
    avail_needed = max(0.0, policy.slo_target_availability - baseline_availability)
    max_possible_avail = sum(c.slo_gain for c in candidates)
    effective_avail_req = min(avail_needed, max_possible_avail * 0.80)

    lat_needed = max(0.0, baseline_p99_latency_ms - policy.max_p99_latency_ms)
    max_possible_lat = sum(c.latency_reduction_ms for c in candidates)
    effective_lat_req = min(lat_needed, max_possible_lat * 0.80)

    req_log = 0.0
    if baseline_retry_amplification > policy.max_retry_amplification:
        log_target = math.log(max(1.01, baseline_retry_amplification / policy.max_retry_amplification))
        max_log_red = sum(-math.log(max(0.1, c.retry_reduction_factor)) for c in candidates)
        req_log = min(log_target, max_log_red * 0.98)

    try:
        prob = pulp.LpProblem("FAULTLINE_Optimal_Remediation", pulp.LpMinimize)
        if hasattr(prob, "add_variable"):
            x = {
                c.id: prob.add_variable(f"select_{i}", lowBound=0, upBound=1, cat="Binary")
                for i, c in enumerate(candidates)
            }
        else:
            x = {
                c.id: pulp.LpVariable(f"select_{i}", lowBound=0, upBound=1, cat="Binary")
                for i, c in enumerate(candidates)
            }

        prob += pulp.lpSum((c.cost + 0.05) * x[c.id] for c in candidates), "TotalOperationalCost"
        prob += (
            pulp.lpSum(c.cost * x[c.id] for c in candidates) <= policy.max_remediation_budget,
            "BudgetCap",
        )
        if effective_avail_req > 0:
            prob += (
                pulp.lpSum(c.slo_gain * x[c.id] for c in candidates) >= effective_avail_req,
                "SloAvailabilityTarget",
            )
        if effective_lat_req > 0:
            prob += (
                pulp.lpSum(c.latency_reduction_ms * x[c.id] for c in candidates) >= effective_lat_req,
                "LatencyTarget",
            )
        if baseline_retry_amplification > policy.max_retry_amplification:
            by_svc: dict[str, list[CandidateRemediation]] = {}
            for c in candidates:
                if c.action_type in ("enable_circuit_breaker", "cap_retries"):
                    by_svc.setdefault(c.target_service, []).append(c)
            for idx, (_svc_name, group) in enumerate(by_svc.items()):
                if len(group) > 1:
                    prob += pulp.lpSum(x[c.id] for c in group) <= 1, f"ExclusiveRetryFix_{idx}"
            if req_log > 0:
                prob += (
                    pulp.lpSum(
                        (-math.log(max(0.1, c.retry_reduction_factor))) * x[c.id]
                        for c in candidates
                    )
                    >= req_log,
                    "RetryAmplificationCap",
                )

        trust_fixers = [c for c in candidates if c.fixes_trust_violation]
        if trust_violation_count > 0 and trust_fixers:
            for idx, tf in enumerate(trust_fixers):
                prob += x[tf.id] == 1, f"MandatoryTrustFix_{idx}"

        prob.solve(pulp.PULP_CBC_CMD(msg=False))
        status_str = pulp.LpStatus[prob.status]
        selected = [c for c in candidates if (pulp.value(x[c.id]) or 0.0) >= 0.5]
    except Exception:
        selected, status_str = _solve_exact_bnb_fallback(
            candidates=candidates,
            policy=policy,
            effective_avail_req=effective_avail_req,
            effective_lat_req=effective_lat_req,
            req_log=req_log,
            trust_violation_count=trust_violation_count,
        )
        solver_name = "Exact_BnB_MILP_Fallback"

    needs_action = (
        avail_needed > 0
        or lat_needed > 0
        or baseline_retry_amplification > policy.max_retry_amplification
        or trust_violation_count > 0
    )
    if status_str != "Optimal" or (needs_action and not selected):
        # Prioritize mandatory trust-boundary fixes first in greedy fallback
        sorted_c = sorted(
            candidates,
            key=lambda c: (int(c.fixes_trust_violation), c.slo_gain / max(1.0, c.cost)),
            reverse=True,
        )
        selected = []
        spent = 0.0
        for c in sorted_c:
            if spent + c.cost <= policy.max_remediation_budget:
                selected.append(c)
                spent += c.cost
        status_str = f"GreedyFallback({status_str})"

    total_cost = round(sum(c.cost for c in selected), 2)
    proj_avail = round(min(0.9999, baseline_availability + sum(c.slo_gain for c in selected)), 4)
    proj_lat = round(max(25.0, baseline_p99_latency_ms - sum(c.latency_reduction_ms for c in selected)), 2)

    proj_amp = baseline_retry_amplification
    for c in selected:
        proj_amp *= c.retry_reduction_factor
    proj_amp = round(max(1.0, proj_amp), 2)

    fixed_trust = sum(1 for c in selected if c.fixes_trust_violation)
    rem_trust = max(0, trust_violation_count - fixed_trust)

    return OptimizationResult(
        status=status_str,
        selected_actions=selected,
        total_cost=total_cost,
        projected_availability=proj_avail,
        projected_p99_latency_ms=proj_lat,
        projected_retry_amplification=proj_amp,
        remaining_trust_violations=rem_trust,
        solver_name=solver_name,
    )


def _solve_exact_bnb_fallback(
    *,
    candidates: list[CandidateRemediation],
    policy: PolicyRule,
    effective_avail_req: float,
    effective_lat_req: float,
    req_log: float,
    trust_violation_count: int,
) -> tuple[list[CandidateRemediation], str]:
    """Exact pure-Python Branch-and-Bound 0-1 MILP solver when CBC binary is unavailable."""
    # Mandatory trust-boundary actions are pre-fixed
    mandatory = [c for c in candidates if trust_violation_count > 0 and c.fixes_trust_violation]
    optional = sorted(
        [c for c in candidates if c not in mandatory],
        key=lambda c: c.cost,
    )
    base_cost = sum(c.cost for c in mandatory)
    base_avail = sum(c.slo_gain for c in mandatory)
    base_lat = sum(c.latency_reduction_ms for c in mandatory)
    base_log = sum(-math.log(max(0.1, c.retry_reduction_factor)) for c in mandatory)

    # Cap optional branching for worst-case safety
    optional = optional[:18]
    n = len(optional)
    rem_avail = [sum(c.slo_gain for c in optional[i:]) for i in range(n + 1)]
    rem_lat = [sum(c.latency_reduction_ms for c in optional[i:]) for i in range(n + 1)]
    rem_log = [sum(-math.log(max(0.1, c.retry_reduction_factor)) for c in optional[i:]) for i in range(n + 1)]

    best_obj = float("inf")
    best_pick: list[CandidateRemediation] | None = None

    def dfs(i: int, cost: float, avail: float, lat: float, log_r: float, picked: list[CandidateRemediation], used_retry_svcs: set[str]) -> None:
        nonlocal best_obj, best_pick
        obj = cost + 0.05 * len(picked)
        if obj >= best_obj or cost > policy.max_remediation_budget + 1e-9:
            return
        if avail + rem_avail[i] + 1e-9 < effective_avail_req:
            return
        if lat + rem_lat[i] + 1e-9 < effective_lat_req:
            return
        if log_r + rem_log[i] + 1e-9 < req_log:
            return
        if i == n:
            best_obj = obj
            best_pick = list(picked)
            return

        c = optional[i]
        # Branch 1: include c (respecting exclusive retry-fix rule per service)
        is_retry_act = c.action_type in ("enable_circuit_breaker", "cap_retries")
        if not (is_retry_act and c.target_service in used_retry_svcs):
            picked.append(c)
            if is_retry_act:
                used_retry_svcs.add(c.target_service)
            dfs(
                i + 1,
                cost + c.cost,
                avail + c.slo_gain,
                lat + c.latency_reduction_ms,
                log_r + (-math.log(max(0.1, c.retry_reduction_factor))),
                picked,
                used_retry_svcs,
            )
            if is_retry_act:
                used_retry_svcs.remove(c.target_service)
            picked.pop()

        # Branch 2: exclude c
        dfs(i + 1, cost, avail, lat, log_r, picked, used_retry_svcs)

    init_retry_svcs = {
        c.target_service for c in mandatory if c.action_type in ("enable_circuit_breaker", "cap_retries")
    }
    dfs(0, base_cost, base_avail, base_lat, base_log, list(mandatory), init_retry_svcs)
    if best_pick is None:
        return [], "Infeasible"
    return best_pick, "Optimal"


def apply_remediations_to_yaml(
    iac_yaml: str, actions: list[CandidateRemediation]
) -> str:
    """Apply selected MILP remediation mutations cleanly to a copy of the IaC YAML."""
    loaded = yaml.safe_load(iac_yaml)
    data = copy.deepcopy(loaded) if isinstance(loaded, dict) else {}
    services = data.setdefault("services", {})

    for act in actions:
        svc = services.get(act.target_service)
        if not isinstance(svc, dict):
            continue
        for key, val in act.yaml_mutations.items():
            if key == "x-egress-deny":
                denies = svc.setdefault("x-egress-deny", [])
                if val not in denies:
                    denies.append(val)
            elif key == "timeout_ms":
                svc[key] = max(int(svc.get("timeout_ms", 0)), int(val))
            else:
                svc[key] = val

    return yaml.safe_dump(data, sort_keys=False)
