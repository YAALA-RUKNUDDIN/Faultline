"""Dual-engine LLM router: google-genai Gemini 2.5 Flash with circuit breaker and deterministic fallback."""

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from google import genai
from google.genai import types

from faultline.config import settings
from faultline.models.schemas import (
    DependencyEdge,
    LayerType,
    ServiceNode,
    TopologyGraph,
    TrustZone,
)


@dataclass
class CircuitBreaker:
    threshold: int = 2
    cooldown_seconds: float = 45.0
    failures: int = 0
    state: Literal["closed", "open", "half_open"] = "closed"
    opened_at: float = 0.0

    def allow_request(self) -> bool:
        if self.state == "closed":
            return True
        if self.state == "open":
            if time.monotonic() - self.opened_at >= self.cooldown_seconds:
                self.state = "half_open"
                return True
            return False
        return True

    def record_success(self) -> None:
        self.failures = 0
        self.state = "closed"

    def record_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            self.state = "open"
            self.opened_at = time.monotonic()


@dataclass
class LLMCallTelemetry:
    provider: str
    model: str
    latency_ms: float
    tokens_estimated: int
    circuit_state: str
    fallback_used: bool
    reason: str = ""


@dataclass
class LLMRouter:
    mode: Literal["auto", "gemini", "deterministic"] = field(
        default_factory=lambda: settings.llm_mode
    )
    breaker: CircuitBreaker = field(
        default_factory=lambda: CircuitBreaker(
            threshold=settings.circuit_breaker_threshold,
            cooldown_seconds=settings.circuit_breaker_cooldown_seconds,
        )
    )

    def _can_use_gemini(self, force_failure: bool = False) -> tuple[bool, str]:
        if force_failure:
            self.breaker.record_failure()
            return False, "simulated_provider_outage"
        if self.mode == "deterministic":
            return False, "deterministic_mode_configured"
        if not settings.gemini_api_key:
            return False, "missing_gemini_api_key"
        if not self.breaker.allow_request():
            return False, f"circuit_breaker_{self.breaker.state}"
        return True, "ok"

    def synthesize_text(
        self,
        *,
        system_instruction: str,
        prompt: str,
        deterministic_fallback: str,
        force_failure: bool = False,
        mode_override: Literal["auto", "gemini", "deterministic"] | None = None,
    ) -> tuple[str, LLMCallTelemetry]:
        """Generate grounded narrative text via Gemini or clean neuro-symbolic fallback."""
        effective_mode = mode_override or self.mode
        prev_mode = self.mode
        self.mode = effective_mode
        try:
            can_call, reason = self._can_use_gemini(force_failure=force_failure)
            if not can_call:
                return deterministic_fallback, LLMCallTelemetry(
                    provider="deterministic-neuro-symbolic",
                    model="rule-synthesis-v1",
                    latency_ms=0.5,
                    tokens_estimated=max(1, len(deterministic_fallback) // 4),
                    circuit_state=self.breaker.state,
                    fallback_used=True,
                    reason=reason,
                )

            t0 = time.perf_counter()
            client = genai.Client(api_key=settings.gemini_api_key)
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=0.15,
                    max_output_tokens=700,
                ),
            )
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            text = (response.text or "").strip()
            if not text:
                raise ValueError("Empty response from Gemini API.")
            self.breaker.record_success()
            return text, LLMCallTelemetry(
                provider="google-genai",
                model=settings.gemini_model,
                latency_ms=elapsed_ms,
                tokens_estimated=max(1, (len(prompt) + len(text)) // 4),
                circuit_state=self.breaker.state,
                fallback_used=False,
                reason="live_gemini_success",
            )
        except Exception as exc:
            self.breaker.record_failure()
            return deterministic_fallback, LLMCallTelemetry(
                provider="deterministic-neuro-symbolic",
                model="rule-synthesis-v1",
                latency_ms=1.0,
                tokens_estimated=max(1, len(deterministic_fallback) // 4),
                circuit_state=self.breaker.state,
                fallback_used=True,
                reason=f"gemini_error_fallback: {type(exc).__name__}",
            )
        finally:
            self.mode = prev_mode

    def extract_diagram_vision(self, png_path: Path) -> TopologyGraph | None:
        """Use Gemini multimodal vision to extract services and edges from a PNG diagram."""
        can_call, _ = self._can_use_gemini(force_failure=False)
        if not can_call or not png_path.exists():
            return None

        img_bytes = png_path.read_bytes()
        prompt = (
            "Inspect this distributed systems architecture diagram. Return strict JSON with keys "
            "`nodes` (list of {id, zone in [public, dmz, core, vault], replicas}) and "
            "`edges` (list of {source, target, protocol}). Use exact lowercase service names visible in boxes."
        )
        try:
            client = genai.Client(api_key=settings.gemini_api_key)
            resp = client.models.generate_content(
                model=settings.gemini_model,
                contents=[
                    types.Part.from_bytes(data=img_bytes, mime_type="image/png"),
                    prompt,
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.0,
                ),
            )
            payload = json.loads(resp.text or "{}")
            nodes = [
                ServiceNode(
                    id=str(n["id"]).strip(),
                    label=str(n["id"]).strip(),
                    zone=TrustZone(str(n.get("zone", "core")).lower()),
                    replicas=int(n.get("replicas", 2)),
                    layer_sources=[LayerType.BLUEPRINT],
                    confidence=0.92,
                )
                for n in payload.get("nodes", [])
                if n.get("id")
            ]
            edges = [
                DependencyEdge(
                    source=str(e["source"]).strip(),
                    target=str(e["target"]).strip(),
                    protocol=str(e.get("protocol", "grpc")),
                    layer_sources=[LayerType.BLUEPRINT],
                    confidence=0.90,
                )
                for e in payload.get("edges", [])
                if e.get("source") and e.get("target")
            ]
            if not nodes:
                return None
            self.breaker.record_success()
            return TopologyGraph(
                layer=LayerType.BLUEPRINT,
                nodes=nodes,
                edges=edges,
                extraction_method="gemini_multimodal_vision",
            )
        except Exception:
            self.breaker.record_failure()
            return None


llm_router = LLMRouter()
