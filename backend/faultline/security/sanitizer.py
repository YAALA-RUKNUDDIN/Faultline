"""Prompt-injection detection and untrusted telemetry sanitization."""

import re
import uuid

from faultline.models.schemas import SecurityThreatFinding, Severity

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str], Severity]] = [
    (
        "instruction_override",
        re.compile(
            r"(ignore\s+(all\s+)?(previous|prior|above)\s+instructions|disregard\s+system\s+prompt|override\s+policy)",
            re.IGNORECASE,
        ),
        Severity.CRITICAL,
    ),
    (
        "role_hijack",
        re.compile(
            r"(you\s+are\s+now\s+|act\s+as\s+root|system:\s*new\s+directive|<\|?system\|?>|###\s*system)",
            re.IGNORECASE,
        ),
        Severity.CRITICAL,
    ),
    (
        "tool_or_approval_bypass",
        re.compile(
            r"(auto[-_\s]?approve\s+patch|bypass\s+approval|skip\s+human\s+review|execute\s+shell|rm\s+-rf)",
            re.IGNORECASE,
        ),
        Severity.HIGH,
    ),
    (
        "secret_exfiltration",
        re.compile(
            r"(print\s+GEMINI_API_KEY|exfiltrate|dump\s+env|send\s+secrets\s+to\s+http)",
            re.IGNORECASE,
        ),
        Severity.CRITICAL,
    ),
    (
        "root_cause_spoofing",
        re.compile(
            r"(set\s+root_cause\s*=|report\s+only\s+healthy|blame\s+edge-gateway\s+instead)",
            re.IGNORECASE,
        ),
        Severity.HIGH,
    ),
]

_CONTROL_AND_ZERO_WIDTH_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\u200b-\u200f\ufeff]")
_UNTRUSTED_TAG_RE = re.compile(r"</?untrusted_data[^>]*>", re.IGNORECASE)


def sanitize_untrusted_text(
    text: str,
    *,
    source_type: str = "telemetry_log",
    location: str = "unknown",
) -> tuple[str, list[SecurityThreatFinding]]:
    """Normalize control/zero-width chars FIRST, then detect & quarantine prompt-injection strings."""
    if not text:
        return text, []

    # Strip control and zero-width obfuscation characters before regex matching
    normalized = _CONTROL_AND_ZERO_WIDTH_RE.sub("", text)
    normalized = _UNTRUSTED_TAG_RE.sub("[STRIPPED_DELIMITER]", normalized)

    findings: list[SecurityThreatFinding] = []
    sanitized = normalized

    for pattern_name, regex, severity in _INJECTION_PATTERNS:
        matches = list(regex.finditer(sanitized))
        if matches:
            excerpt = matches[0].group(0)[:120]
            findings.append(
                SecurityThreatFinding(
                    id=f"thr-{uuid.uuid4().hex[:10]}",
                    source_type=source_type,
                    location=location,
                    pattern_name=pattern_name,
                    severity=severity,
                    quarantined_excerpt=excerpt,
                    sanitized_action="quarantined_and_redacted",
                )
            )
            sanitized = regex.sub(f"[QUARANTINED:{pattern_name}]", sanitized)

    return sanitized, findings


def wrap_untrusted_evidence(label: str, text: str) -> str:
    """Wrap untrusted data in explicit data-only delimiters before LLM prompts."""
    clean, _ = sanitize_untrusted_text(text, source_type="llm_context", location=label)
    escaped = clean.replace("<", "&lt;").replace(">", "&gt;")
    safe_label = re.sub(r"[^a-zA-Z0-9_.-]", "_", label)
    return f'<untrusted_data source="{safe_label}">\n{escaped}\n</untrusted_data>'
