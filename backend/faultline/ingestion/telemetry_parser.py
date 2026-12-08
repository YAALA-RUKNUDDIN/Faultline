"""Runtime JSONL telemetry span parser with deduplication and prompt-injection sanitization."""

import json
from collections import defaultdict

import numpy as np

from faultline.models.schemas import (
    DependencyEdge,
    LayerType,
    SecurityThreatFinding,
    ServiceNode,
    TelemetrySpan,
    TopologyGraph,
    TrustZone,
)
from faultline.security.sanitizer import sanitize_untrusted_text


def parse_telemetry_jsonl(
    jsonl_text: str,
) -> tuple[list[TelemetrySpan], TopologyGraph, list[SecurityThreatFinding]]:
    """Parse JSONL trace spans, deduplicate span IDs, sanitize untrusted logs, and extract runtime graph."""
    spans: list[TelemetrySpan] = []
    threats: list[SecurityThreatFinding] = []
    seen_span_ids: set[str] = set()
    warnings: list[str] = []

    svc_stats: dict[str, list[TelemetrySpan]] = defaultdict(list)
    edge_stats: dict[tuple[str, str], list[TelemetrySpan]] = defaultdict(list)

    for line_no, raw_line in enumerate(jsonl_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            warnings.append(f"Malformed JSON telemetry at line {line_no} skipped.")
            continue

        span_id = str(obj.get("span_id", f"line-{line_no}"))
        if span_id in seen_span_ids:
            continue
        seen_span_ids.add(span_id)

        raw_msg = str(obj.get("log_message", ""))
        clean_msg, msg_threats = sanitize_untrusted_text(
            raw_msg, source_type="telemetry_span", location=f"line:{line_no}:{span_id}"
        )
        if msg_threats:
            threats.extend(msg_threats)

        raw_service = str(obj.get("service", "unknown-service"))
        clean_service, svc_threats = sanitize_untrusted_text(
            raw_service, source_type="telemetry_service_label", location=f"line:{line_no}"
        )
        if svc_threats:
            threats.extend(svc_threats)

        raw_target = obj.get("target_service")
        clean_target: str | None = None
        if raw_target is not None:
            clean_target, tgt_threats = sanitize_untrusted_text(
                str(raw_target), source_type="telemetry_target_label", location=f"line:{line_no}"
            )
            if tgt_threats:
                threats.extend(tgt_threats)

        span = TelemetrySpan(
            trace_id=str(obj.get("trace_id", f"tr-{line_no}")),
            span_id=span_id,
            parent_span_id=obj.get("parent_span_id"),
            service=clean_service,
            target_service=clean_target,
            timestamp_ms=int(obj.get("timestamp_ms", 0)),
            duration_ms=float(obj.get("duration_ms", 0.0)),
            status_code=int(obj.get("status_code", 200)),
            is_error=bool(obj.get("is_error", int(obj.get("status_code", 200)) >= 500)),
            retry_attempt=int(obj.get("retry_attempt", 0)),
            pool_utilization=float(obj.get("pool_utilization", 0.15)),
            log_message=clean_msg,
            sanitized=bool(msg_threats or svc_threats or (raw_target is not None and clean_target != str(raw_target))),
        )
        spans.append(span)
        svc_stats[span.service].append(span)
        if span.target_service:
            edge_stats[(span.service, span.target_service)].append(span)

    nodes: list[ServiceNode] = []
    for svc, svc_spans in sorted(svc_stats.items()):
        durations = [s.duration_ms for s in svc_spans]
        p99 = float(np.percentile(durations, 99)) if durations else 0.0
        err_count = sum(1 for s in svc_spans if s.is_error)
        nodes.append(
            ServiceNode(
                id=svc,
                label=svc,
                zone=TrustZone.CORE,
                layer_sources=[LayerType.RUNTIME],
                confidence=1.0,
                metadata={
                    "span_count": len(svc_spans),
                    "error_count": err_count,
                    "p99_latency_ms": round(p99, 2),
                },
            )
        )

    edges: list[DependencyEdge] = []
    for (src, dst), e_spans in sorted(edge_stats.items()):
        durations = [s.duration_ms for s in e_spans]
        p99 = float(np.percentile(durations, 99)) if durations else 0.0
        err_count = sum(1 for s in e_spans if s.is_error)
        edges.append(
            DependencyEdge(
                source=src,
                target=dst,
                protocol="observed_rpc",
                call_count=len(e_spans),
                error_count=err_count,
                p99_latency_ms=round(p99, 2),
                layer_sources=[LayerType.RUNTIME],
                confidence=1.0,
            )
        )

    runtime_graph = TopologyGraph(
        layer=LayerType.RUNTIME,
        nodes=nodes,
        edges=edges,
        extraction_method="otel_jsonl_aggregator",
        warnings=warnings,
    )
    return spans, runtime_graph, threats
