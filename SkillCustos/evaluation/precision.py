"""Evaluate all inputs with GLM evidence, verify provenance, separate errors."""

import json
import os
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from frozen300 import ROOT, samples
from refresh import base, read
from skillcustos.layer4.verify import VERIFY_PROMPT, adjudicate
from skillcustos.models.client import Client
from skillcustos.pipeline import PROMPT, digest
from skillcustos.schemas import Policy

policy = Policy.model_validate_json((ROOT / "configs/policy.json").read_bytes())


def one(r):
    d = base / r["id"]
    if not (d / "origin.json").exists():
        return
    parent = ROOT / "runs" / read(d, "origin")["source"] / r["id"]
    src = parent
    if (d / "retry" / "scan_manifest.json").exists():
        src = d / "retry"
    if (d / "retry2" / "scan_manifest.json").exists():
        src = d / "retry2"
    pkg, res, req, review, meta = [
        read(src, k)
        for k in [
            "01_package",
            "02_resources",
            "03_request",
            "03_review",
            "scan_manifest",
        ]
    ]
    assert (
        digest(PROMPT) == meta["prompt_sha256"]
        and digest(policy.model_dump()) == meta["policy_sha256"]
    )
    assert req["package"] == pkg and req["resources"] == res
    if (d / "final.json").exists():
        existing = read(d, "final")
        if existing["source"] == str(src.relative_to(ROOT)) and existing[
            "verify_prompt"
        ] == digest(VERIFY_PROMPT):
            return
    if meta.get("confirmation_prompt_sha256") == digest(VERIFY_PROMPT):
        z = read(src, "04_decision")
        calls = []
    else:

        class Lazy:
            def __init__(self):
                self.calls = []

            def invoke(self, *args):
                c = Client()
                try:
                    return c.invoke(*args)
                finally:
                    self.calls.extend(c.calls)

        client = Lazy()
        z = adjudicate(pkg, res, review, policy, req, client)
        calls = client.calls
    if z["decision"]:
        assert any(c["success"] and c["kind"] == "review" for c in meta["model_calls"])
    report = dict(
        source=str(src.relative_to(ROOT)),
        verify_prompt=digest(VERIFY_PROMPT),
        result=z,
        additional_calls=calls,
    )
    (d / "final.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))


def summarize():
    stats = {g: Counter(ALLOW=0, BLOCK=0, ERROR=0) for g in ("control", "case")}
    for r in samples():
        d = base / r["id"]
        if not (d / "final.json").exists():
            continue
        report = read(d, "final")
        z = report["result"]
        c = stats[r["group"]]
        c[z["decision"] or "ERROR"] += 1
        c["processed"] += 1
        c[
            "reused_primary"
            if "online300-v3" in report["source"]
            else "fresh_primary_run"
        ] += 1
        if z.get("confirmation"):
            c[z["confirmation"]["finding"]] += 1
        if not z["analysis_complete"] and z["decision"] == "BLOCK":
            c["incomplete_block"] += 1
        if z["errors"]:
            c.update(z["errors"])
        if z["decision"] == "BLOCK":
            if "semantic_conflict" in z["reason_codes"]:
                c["conflict_block"] += 1
            if z["reason_codes"] == ["incomplete_analysis"]:
                c["gap_only"] += 1
        if z["decision"] == "ALLOW" and z["warnings"]:
            c["allow_with_warnings"] += 1
    print(stats, flush=True)
    (base / "metrics.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    os.umask(0o077)
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(one, samples()))
    summarize()
