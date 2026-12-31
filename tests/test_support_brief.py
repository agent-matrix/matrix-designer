import json
import os
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import pytest

from matrix_designer.exporter import to_mb_export
from matrix_designer.support import OUTCOMES, SupportBrief, draft, reviewed_export
from matrix_designer.validate import verdict

TEMPLATE = json.loads((Path(__file__).parent / "fixtures/support-solution.json").read_text())
BRIEF = SupportBrief("support-assistant", OUTCOMES, "tenant-example", "none", "support-v1", "fixture-reader", 0)
TRUSTED = {
    "solution_id": "support-assistant", "decision": "approved", "ref": "fixture:support-001",
    "revision": "sha256:18bfec6295e870d71f3e73a8a8d6f27156be28c8610d075c358682f7a2d48cb1",
}


def review(row):
    return {"solution": TRUSTED, "design_digest": row["bundle"]["provenance"]["design_digest"]}


@pytest.mark.parametrize("key", ["tenant_id", "egress", "oracle", "database_role", "cost_ceiling"])
def test_missing_decision_stays_in_draft(key):
    row = draft(replace(BRIEF, **{key: None}), TEMPLATE)
    assert row["manifest"]["approval"] is None
    assert row["state"] == "draft" and len(row["clarifications"]) == 1
    if key == "database_role":
        assert "read-only" in row["clarifications"][0]
    with pytest.raises(ValueError):
        reviewed_export(row, review=review(row))


def test_deterministic_bundle_and_unchanged_legacy_export():
    row = draft(BRIEF, TEMPLATE)
    assert verdict(row["bundle"])[0] == "approved"
    assert row["manifest"]["approval"] is None
    assert row["manifest"]["required_scopes"] == ["policy.read", "tickets.read"]
    original = deepcopy(row)
    result = reviewed_export(row, review=review(row))
    assert row == original and result["manifest"] == TEMPLATE
    assert result["builder"] == to_mb_export(row["bundle"])
    assert set(result["coverage"]) == set(OUTCOMES)
    for case, batch in zip(OUTCOMES, result["builder"]["mb_next_sequence"]):
        link = result["coverage"][case]
        assert link["test"] in batch["acceptance_criteria"]
        assert link["batch_id"] == batch["batch_id"]
        assert link["allowed_files"] == batch["allowed_files"] == TEMPLATE["allowed_files"]
    saved = json.loads(json.dumps(row))
    assert reviewed_export(saved, review=review(saved)) == result


@pytest.mark.parametrize("field,bad", [
    ("egress", "allow"), ("oracle", "any"), ("tenant_id", "other"),
    ("database_role", "send"), ("cost_ceiling", False), ("outcomes", OUTCOMES + ("send",)),
])
def test_no_scope_growth(field, bad):
    with pytest.raises(ValueError):
        draft(replace(BRIEF, **{field: bad}), TEMPLATE)


def test_tampering_and_missing_review():
    row = draft(BRIEF, TEMPLATE)
    approval = review(row)
    with pytest.raises(ValueError):
        reviewed_export(row, review={})
    row["coverage"]["ticket-summary"]["test"] = "other"
    with pytest.raises(ValueError):
        reviewed_export(row, review=approval)
    row = draft(BRIEF, TEMPLATE)
    row["manifest"]["tools"][0]["id"] = "send"
    with pytest.raises(ValueError):
        reviewed_export(row, review=approval)


@pytest.mark.skipif(not os.getenv("MATRIX_DEFINITIONS"), reason="requires LM-023 checkout")
def test_real_manifest_review(monkeypatch):
    root = Path(os.environ["MATRIX_DEFINITIONS"])
    monkeypatch.syspath_prepend(str(root / "tools"))
    from solution_manifest import load_solution, require_review, validate_solution

    original = load_solution(root / "examples/schemas/valid/solution-manifest-v1.json")
    assert original == TEMPLATE
    row = draft(BRIEF, original)
    validate_solution(row["manifest"])
    export = reviewed_export(row, review=review(row))
    binding = require_review(export["manifest"], trusted_review=TRUSTED)
    assert binding["acceptance_ids"] == list(OUTCOMES)
