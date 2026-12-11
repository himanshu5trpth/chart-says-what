"""Domain engine for Chart Says What? (charttruth)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from evidence_store import EvidenceStore, SourceRecord, TenantIsolationError
from neurosymbolic import (
    GateDecision,
    GateInput,
    KGNode,
    KnowledgeHyperGraph,
    QualifiedRelation,
    WorkflowDAG,
    check_required_event,
    draft_gate,
    sanitize_untrusted_text,
)
from ontology_io import export_jsonld, validate_graph_shapes

SKILL_NAME = 'Chart Says What?'
SKILL_SLUG = 'chart-says-what'
ALIAS = 'charttruth'
VERSION = "0.1.0"
QUIP = 'Putting conflicting chart statements in separate corners so nobody guesses which one is true.'


def run_workflow(
    data: Dict[str, Any],
    subcommand: str = 'scan',
    dry_run: bool = False,
    config: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    tenant_id = str(data.get("tenant_id") or (config or {}).get("tenant_id") or "")
    subject_id = str(data.get("subject_id") or "")
    policy_version = data.get("policy_version")
    feed_current = bool(data.get("feed_current", False))
    scope_complete = bool(data.get("scope_complete", False))

    if not tenant_id:
        raise TenantIsolationError("Missing tenant_id; cross-tenant guard blocked execution.")

    store = EvidenceStore(tenant_id=tenant_id)
    graph = KnowledgeHyperGraph(tenant_id=tenant_id)
    dag = WorkflowDAG()

    assertions = data.get("assertions", [])
    by_pred = {}
    for a in assertions:
        aid = a["id"]
        rec = SourceRecord(tenant_id=tenant_id, subject_id=subject_id, record_id=a["source"], record_type="ClinicalAssertion", version="1", effective_at=f"{a['start']}T00:00:00Z", recorded_at=f"{a['start']}T00:00:00Z", payload={"excerpt": sanitize_untrusted_text(a["excerpt"])})
        store.add_record(rec)
        graph.add_node(KGNode(aid, "ClinicalAssertion", f"{a['predicate']}={a['value']}", {"experiencer": a["experiencer"], "negated": a["negated"], "interval": f"{a['start']}..{a['end']}"}))
        by_pred.setdefault((a["predicate"], a["experiencer"]), []).append(a)

    findings = []
    conflicts = 0
    for (pred, exp), items in by_pred.items():
        if len(items) < 2:
            continue
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                overlaps = not (a["end"] < b["start"] or b["end"] < a["start"])
                incompatible = (a["value"] != b["value"]) or (a["negated"] != b["negated"])
                if overlaps and incompatible:
                    conflicts += 1
                    graph.add_hyperedge(QualifiedRelation(f"conflict-{a['id']}-{b['id']}", "ContradictionCandidate", {"assertion_a": a["id"], "assertion_b": b["id"], "predicate": pred, "experiencer": exp}, (a["source"], b["source"]), "chart-review", str(policy_version or "v1"), "conflicting"))
                    findings.append({"kind": "contradiction_candidate", "status": "conflicting", "item": pred, "detail": f"{a['id']} ({a['value']}) overlaps {b['id']} ({b['value']}) for {exp}", "owner": "clinician-review"})
                elif not overlaps and incompatible:
                    findings.append({"kind": "temporal_evolution", "status": "observed", "item": pred, "detail": f"Disjoint intervals ({a['start']}..{a['end']} vs {b['start']}..{b['end']}): documented evolution, not contradiction.", "owner": "none"})

    if not scope_complete:
        findings.append({"kind": "missing_witness", "status": "unknown", "item": "outside_records", "detail": "Scope incomplete; missing records cannot be treated as negative findings.", "owner": "retrieval-request"})

    decision = draft_gate(GateInput(
        tenant_matches=True,
        subject_verified=bool(subject_id),
        authorized=True,
        source_current=feed_current,
        evidence_complete=scope_complete,
        conflict_present=conflicts > 0,
        policy_version_known=bool(policy_version),
    ))

    repo_root = Path(__file__).resolve().parents[3]
    ctx_path = repo_root / "ontology" / "context.jsonld"
    if not ctx_path.exists():
        ctx_path = Path(__file__).resolve().parents[1] / "assets" / "context.jsonld"
    jsonld = export_jsonld(graph, ctx_path)
    shape_errors = validate_graph_shapes(jsonld)
    if shape_errors:
        decision = GateDecision.REVIEW

    return {
        "skill": SKILL_NAME,
        "slug": SKILL_SLUG,
        "alias": ALIAS,
        "version": VERSION,
        "subcommand": subcommand,
        "dry_run": dry_run,
        "tenant_id": tenant_id,
        "subject_id": subject_id,
        "decision": decision.value,
        "feed_current": feed_current,
        "scope_complete": scope_complete,
        "findings": findings,
        "shape_errors": shape_errors,
        "record_count": len(store.all_records()),
        "node_count": len(graph.nodes),
        "hyperedge_count": len(graph.hyperedges),
        "jsonld": jsonld,
    }
