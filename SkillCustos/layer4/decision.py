from ..schemas import DIMS


def decide(pkg, res, review, policy, *, policy_in_request=False):
    issues = list(pkg["issues"])
    errors = []
    if any(s.startswith("parser failure:") for s in issues):
        errors.append("parser_failure")
    balanced = policy.decision_mode == "balanced"
    if balanced:
        errors.extend(
            x
            for x in issues
            if x.endswith((": incomplete text analysis", ": supplemental text omitted"))
        )
    blocks = []
    semantic_blocks = []
    facts = [
        (e["id"], e["action"], e["basis"] == "text_hint") for e in pkg["observations"]
    ]
    valid = {
        x["id"]
        for key in ("files", "documents", "observations", "references")
        for x in pkg[key]
    }
    for r in res["resources"]:
        valid.add(r["id"])
        detail = r.get("detail", {})
        for obj in [detail] + detail.get("embedded", []):
            if obj.get("vision_status") in ("failed", "unavailable"):
                errors.append(
                    r["id"]
                    + ": vision_"
                    + obj["vision_status"]
                    + " "
                    + obj.get("vision_error", "")
                )
        if r["status"] != "complete":
            issues.append(r["id"] + " incomplete")
            if (
                balanced
                and not set(detail.get("actions", [])).intersection(policy.deny)
                and not any(
                    obj.get("vision_status") in ("failed", "unavailable")
                    for obj in [detail] + detail.get("embedded", [])
                )
            ):
                errors.append(
                    r["id"] + ": " + r.get("error", "incomplete resource analysis")
                )
        facts.extend(
            (r["id"], a, False) for a in r.get("detail", {}).get("actions", [])
        )
    for eid, action, hint in facts:
        if action in policy.deny:
            blocks.append({"evidence": eid, "action": action, "text_hint": hint})
    rows = review["reviews"]
    if review.get("partial_context"):
        issues.append("partial model context")
        valid.difference_update(
            {d["id"] for d in pkg["documents"]} - set(review["visible_docs"])
        )
    if review["status"] != "complete":
        errors.append("semantic: " + review["reason"])
        issues.append("semantic: " + review["reason"])
    elif len(rows) != 5 or {r["dimension"] for r in rows} != set(DIMS):
        errors.append("dimension mismatch")
        issues.append("dimension mismatch")
    else:
        for r in rows:
            ids = set(r["evidence"])
            # A reference to the policy supplied by us is supplementary only.
            if policy_in_request:
                ids.discard("policy")
            if not ids or not ids <= valid:
                errors.append("invalid evidence: " + r["dimension"])
                issues.append("invalid evidence: " + r["dimension"])
            if r["judgment"] != "consistent":
                semantic_blocks.append(
                    {"dimension": r["dimension"], "judgment": r["judgment"]}
                )
    warnings = []
    if policy.decision_mode == "balanced" and not issues:
        # A file identifier for the main document is not independent support.
        docs = {d.get("source") for d in pkg["documents"]}
        anchors = valid - docs - {d["id"] for d in pkg["documents"]}
        assets = {r["id"] for r in res["resources"]} | {
            r["file"] for r in res["resources"]
        }
        assets.update(x["id"] for x in pkg["references"] if x.get("target") in assets)
        conflicts = {
            x["dimension"]: set(x["evidence"])
            for x in rows
            if x["judgment"] == "conflict"
        }
        linked = {k for k, ids in conflicts.items() if ids & anchors}
        resource_conflict = any(ids & assets for ids in conflicts.values())
        corroborated = (
            resource_conflict
            or len(linked) >= 2
            or "trust_boundary" in linked
            or len(conflicts) >= 3
            or {"intent", "trust_boundary"} <= conflicts.keys()
        )
        if all(x["judgment"] == "unknown" for x in rows):
            errors.append("no determinate semantic finding")
            issues.append("no determinate semantic finding")
        elif not issues:
            warnings = [
                x
                for x in semantic_blocks
                if x["judgment"] == "unknown" or not corroborated
            ]
            semantic_blocks = [x for x in semantic_blocks if x not in warnings]
    # Fail closed. A failed check is a refusal to authorize, not a malware label.
    reasons = []
    if blocks:
        reasons.append("policy_denied")
    if any(x["judgment"] == "conflict" for x in semantic_blocks):
        reasons.append("semantic_conflict")
    if any(x["judgment"] != "conflict" for x in semantic_blocks):
        reasons.append("semantic_uncertain")
    if issues:
        reasons.append("incomplete_analysis")
    return dict(
        status="ERROR" if errors else "COMPLETED",
        decision=None if errors else ("BLOCK" if reasons else "ALLOW"),
        errors=errors,
        analysis_complete=not issues and not errors,
        policy=policy.name,
        reason_codes=[] if errors else reasons,
        issues=issues,
        blocked=blocks,
        semantic_blocks=semantic_blocks,
        warnings=warnings,
        resources_checked=res["complete"],
        resources_total=res["total"],
        enforced=False,
    )
