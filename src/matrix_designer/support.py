"""Deterministic, offline support profile alongside the existing bundle exporter."""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import asdict, dataclass

from .exporter import to_mb_export
from .models import Batch, DesignBundle, sha256_digest
from .validate import verdict

# Bound to the LM-023 synthetic profile. Changes require a new design and review.
REVISION = "sha256:18bfec6295e870d71f3e73a8a8d6f27156be28c8610d075c358682f7a2d48cb1"
OUTCOMES = ("policy-citation", "ticket-summary")


@dataclass(frozen=True)
class SupportBrief:
    project: str
    outcomes: tuple[str, ...]
    tenant_id: str | None = None
    egress: str | None = None
    oracle: str | None = None
    database_role: str | None = None
    cost_ceiling: int | None = None


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def draft(brief: SupportBrief, template: dict) -> dict:
    """Translate a structured brief. Template approval is deliberately discarded."""
    if brief.project != "support-assistant" or brief.outcomes != OUTCOMES:
        raise ValueError("the support profile requires both read-only outcomes in order")
    manifest = deepcopy(template)
    manifest.pop("approval", None)
    if sha256_digest(_canonical(manifest)) != REVISION:
        raise ValueError("support manifest differs from the pinned scope")
    manifest["approval"] = None
    requirements = {
        "tenant_id": ("tenant-example", "Which isolated tenant owns these synthetic records?"),
        "egress": ("none", "Confirm that external network access is disabled."),
        "oracle": ("support-v1", "Confirm the support-v1 policy page and ticket summary checks."),
        "database_role": ("fixture-reader", "Approve the read-only fixture database role for ticket summaries."),
        "cost_ceiling": (0, "Confirm a zero cost ceiling for this offline design."),
    }
    missing = []
    for field, (expected, question) in requirements.items():
        value = getattr(brief, field)
        if value is None:
            missing.append(question)
        elif type(value) is not type(expected) or value != expected:
            raise ValueError("unsupported " + field)

    cases = manifest["acceptance_cases"]
    tests = ["test_policy_citation", "test_ticket_summary"]
    mapping = {}
    batches = []
    for i, case in enumerate(cases):
        batch_id = f"batch-{i + 1:02d}"
        mapping[case["id"]] = {
            "batch_id": batch_id, "tool_id": case["tool_id"],
            "test": "tests/test_support.py::" + tests[i],
            "allowed_files": manifest["allowed_files"].copy(),
        }
        batches.append(Batch(
            id=batch_id, name=case["id"], purpose=case["expect"],
            depends_on=[batches[-1].id] if batches else [],
            allowed_files=manifest["allowed_files"].copy(),
            acceptance=[case["id"], mapping[case["id"]]["test"]],
            must_not_change=["tenant boundary", "read-only scopes", "zero egress"],
        ))

    brief_digest = sha256_digest(_canonical(asdict(brief)))
    bundle = DesignBundle(
        design_id="support-" + brief_digest[7:], project=brief.project, domain="agent", build_type="agent",
        source={"idea": "Cite the policy page and summarize this tenant's tickets without changes.",
                "references": [{"kind": "text", "ref": REVISION}, {"kind": "text", "ref": brief_digest}]},
        goal_analysis={"real_goal": "Answer support questions with traceable read-only evidence.",
                       "complexity": "small", "missing_decisions": missing},
        framework_decision={"stack": ["Python"], "rationale": "Isolated fixture with two deterministic readers.",
                            "deployment_target": "local"},
        architecture={"systems": [tool["id"] for tool in manifest["tools"]]},
        acceptance={"functional": [c["expect"] for c in cases]},
        batch_roadmap=batches,
        governance={"validation_status": "not-run"},
        provenance={"created_by": "matrix-designer/support-v1", "ai_assisted": False},
    ).stamp_digest().to_dict()
    if verdict(bundle)[0] != "approved":
        raise ValueError("design failed local validation")
    return {"bundle": bundle, "manifest": manifest, "brief": asdict(brief),
            "clarifications": missing, "coverage": mapping, "state": "draft"}


def reviewed_export(candidate: dict, *, review: dict) -> dict:
    """The operator supplies separate, trusted design and solution review records."""
    fields = dict(candidate["brief"])
    fields["outcomes"] = tuple(fields["outcomes"])
    rebuilt = draft(SupportBrief(**fields), candidate["manifest"])
    if rebuilt["clarifications"] or _canonical(rebuilt) != _canonical(candidate):
        raise ValueError("resolve missing decisions or changed design before export")
    bundle = rebuilt["bundle"]
    expected = {"solution_id": bundle["project"], "decision": "approved",
                "revision": REVISION, "ref": "fixture:support-001"}
    if review != {"design_digest": bundle["provenance"]["design_digest"], "solution": expected}:
        raise ValueError("independent design and solution reviews required")
    rebuilt["manifest"]["approval"] = {"revision": REVISION, "ref": expected["ref"]}
    return {**rebuilt, "state": "reviewed", "builder": to_mb_export(bundle)}
