"""W3C PROV-AGENT lineage builder (arXiv:2508.02866 inspired)."""

from typing import Any

from faultline.agents.contracts import AGENT_PERMISSIONS, AgentRoleName
from faultline.models.schemas import ProvBundle


class ProvAgentTracker:
    """Constructs a structured W3C PROV-JSON lineage bundle during an investigation."""

    def __init__(self, investigation_id: str) -> None:
        self.bundle = ProvBundle(investigation_id=investigation_id)
        for role, spec in AGENT_PERMISSIONS.items():
            self.bundle.agents[f"faultline:agent/{role}"] = {
                "prov:type": "prov:SoftwareAgent",
                "faultline:role": role,
                "faultline:allowedTools": list(spec.allowed_tools),
                "faultline:canModifyIacDirectly": spec.can_modify_iac_directly,
            }

    def record_entity(self, entity_id: str, label: str, attributes: dict[str, Any] | None = None) -> str:
        fq_id = f"faultline:entity/{entity_id}"
        attrs = {"prov:label": label, **(attributes or {})}
        self.bundle.entities[fq_id] = attrs
        return fq_id

    def record_activity(
        self,
        *,
        activity_id: str,
        agent: AgentRoleName,
        label: str,
        used_entities: list[str],
        generated_entities: list[str],
        attributes: dict[str, Any] | None = None,
    ) -> str:
        act_fq = f"faultline:activity/{activity_id}"
        agent_fq = f"faultline:agent/{agent}"
        self.bundle.activities[act_fq] = {
            "prov:label": label,
            **(attributes or {}),
        }
        self.bundle.wasAttributedTo[f"attr-{activity_id}"] = {
            "prov:entity": act_fq,
            "prov:agent": agent_fq,
        }
        for idx, ent in enumerate(used_entities):
            self.bundle.used[f"use-{activity_id}-{idx}"] = {
                "prov:activity": act_fq,
                "prov:entity": ent,
            }
        for idx, ent in enumerate(generated_entities):
            self.bundle.wasGeneratedBy[f"gen-{activity_id}-{idx}"] = {
                "prov:entity": ent,
                "prov:activity": act_fq,
            }
            self.bundle.wasAttributedTo[f"eattr-{activity_id}-{idx}"] = {
                "prov:entity": ent,
                "prov:agent": agent_fq,
            }
        return act_fq
