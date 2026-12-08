"""SLO and trust-boundary policy YAML parser."""

import yaml

from faultline.models.schemas import PolicyRule, TrustZone


def parse_policy_yaml(policy_yaml: str) -> PolicyRule:
    data = yaml.safe_load(policy_yaml) or {}
    forbidden_raw = data.get("forbidden_zone_transitions") or [
        ["public", "vault"],
        ["dmz", "vault"],
    ]
    forbidden: list[tuple[TrustZone, TrustZone]] = []
    for pair in forbidden_raw:
        if isinstance(pair, (list, tuple)) and len(pair) == 2:
            forbidden.append((TrustZone(str(pair[0]).lower()), TrustZone(str(pair[1]).lower())))

    approval_zones_raw = data.get("require_human_approval_for_zones") or ["core", "vault"]
    approval_zones = [TrustZone(str(z).lower()) for z in approval_zones_raw]

    return PolicyRule(
        slo_target_availability=float(data.get("slo_target_availability", 0.99)),
        max_p99_latency_ms=float(data.get("max_p99_latency_ms", 450.0)),
        max_retry_amplification=float(data.get("max_retry_amplification", 4.0)),
        min_critical_replicas=int(data.get("min_critical_replicas", 2)),
        forbidden_zone_transitions=forbidden,
        require_human_approval_for_zones=approval_zones,
        max_remediation_budget=float(data.get("max_remediation_budget", 100.0)),
    )
