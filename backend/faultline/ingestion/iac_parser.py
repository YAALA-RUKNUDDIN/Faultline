"""Infrastructure-as-Code (Docker Compose / Service Manifest) YAML parser."""

import yaml

from faultline.models.schemas import (
    DependencyEdge,
    LayerType,
    ServiceNode,
    TopologyGraph,
    TrustZone,
)


def parse_iac_yaml(yaml_text: str) -> TopologyGraph:
    """Parse Docker Compose / FAULTLINE service manifest YAML into canonical IaC graph."""
    data = yaml.safe_load(yaml_text) or {}
    services = data.get("services", {}) or {}
    nodes: list[ServiceNode] = []
    edges: list[DependencyEdge] = []
    warnings: list[str] = []

    for svc_name, cfg in services.items():
        if not isinstance(cfg, dict):
            warnings.append(f"Skipping non-mapping service entry '{svc_name}'.")
            continue
        zone_raw = str(cfg.get("x-zone", "core")).lower()
        zone = TrustZone(zone_raw) if zone_raw in TrustZone._value2member_map_ else TrustZone.CORE
        replicas = int(cfg.get("replicas", 1))
        timeout_ms = int(cfg.get("timeout_ms", 1200))
        retries = int(cfg.get("retries", 0))
        circuit_breaker = bool(cfg.get("circuit_breaker", False))
        connection_pool = int(cfg.get("connection_pool", 30))
        capacity_rps = float(cfg.get("capacity_rps", 400.0))

        nodes.append(
            ServiceNode(
                id=svc_name,
                label=svc_name,
                zone=zone,
                replicas=replicas,
                timeout_ms=timeout_ms,
                retries=retries,
                circuit_breaker=circuit_breaker,
                connection_pool=connection_pool,
                capacity_rps=capacity_rps,
                layer_sources=[LayerType.IAC],
                confidence=1.0,
                metadata={
                    "image": cfg.get("image", ""),
                    "egress_deny": list(cfg.get("x-egress-deny") or []),
                },
            )
        )

        depends = cfg.get("depends_on", []) or []
        if isinstance(depends, dict):
            depends = list(depends.keys())
        for dep in depends:
            edges.append(
                DependencyEdge(
                    source=svc_name,
                    target=str(dep),
                    protocol="declared",
                    timeout_ms=timeout_ms,
                    retries=retries,
                    layer_sources=[LayerType.IAC],
                    confidence=1.0,
                )
            )

    return TopologyGraph(
        layer=LayerType.IAC,
        nodes=nodes,
        edges=edges,
        extraction_method="yaml_iac_parser",
        warnings=warnings,
    )
