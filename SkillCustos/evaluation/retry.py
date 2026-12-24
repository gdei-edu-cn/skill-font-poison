"""Repeat failed semantic calls while retaining successful image descriptions."""

import fcntl
import json
import os
import time

from frozen300 import DATA, ROOT, samples
from refresh import base, read
from skillcustos.layer3.review import semantic
from skillcustos.layer4.verify import VERIFY_PROMPT, adjudicate
from skillcustos.models.client import Client
from skillcustos.pipeline import digest, scan
from skillcustos.schemas import Policy


def retry(r, second=False):
    with (base / r["id"] / "retry.lock").open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        _retry(r, second)


def _retry(r, second):
    d = base / r["id"]
    if not (d / "scan_manifest.json").exists():
        return
    out = d / ("retry2" if second else "retry")
    if second:
        d = d / "retry"
        if not (d / "scan_manifest.json").exists():
            return
    old = read(d, "04_decision")
    if (
        not old["errors"]
        or "semantic: missing_primary_document" in old["errors"]
        or out.exists()
    ):
        return
    if any("vision_" in e for e in old["errors"]):
        z = scan(DATA[r["group"]] / r["name"], out)
        print(z["errors"], flush=True)
        return
    pkg, res, meta = [
        read(d, k) for k in ("01_package", "02_resources", "scan_manifest")
    ]
    policy = Policy.model_validate_json((ROOT / "configs/policy.json").read_bytes())
    client = Client()
    start = time.monotonic()
    req, review = semantic(pkg, res, policy, client)
    z = adjudicate(pkg, res, review, policy, req, client)
    meta.update(
        model_calls=[x for x in meta["model_calls"] if x["kind"] == "vision"]
        + client.calls,
        confirmation_prompt_sha256=digest(VERIFY_PROMPT),
        runtime_seconds=time.monotonic() - start,
        version="0.4.0",
        reused_visual=True,
    )
    out.mkdir(mode=0o700, exist_ok=True)
    for k, v in [
        ("01_package", pkg),
        ("02_resources", res),
        ("03_request", req),
        ("03_review", review),
        ("04_decision", z),
        ("scan_manifest", meta),
    ]:
        (out / (k + ".json")).write_text(json.dumps(v, ensure_ascii=False, indent=2))
    print(
        z["status"],
        z["errors"],
        [x.get("http_status") for x in client.calls],
        flush=True,
    )


if __name__ == "__main__":
    os.umask(0o077)
    for r in sorted(
        samples(),
        key=lambda x: (
            -sum(
                1
                for p in (base / x["id"]).glob("02_resources.json")
                if "visual_description" in p.read_text()
            )
        ),
    ):
        retry(r)
