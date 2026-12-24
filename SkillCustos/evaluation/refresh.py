"""Re-extract every package. Reuse only complete GLM records with unchanged inputs."""

import json
import os
from concurrent.futures import ThreadPoolExecutor

from frozen300 import DATA, ROOT, samples
from skillcustos.pipeline import PROMPT, digest, isolated, scan
from skillcustos.schemas import Policy

old = ROOT / "runs/online300-v3"
base = ROOT / "runs/online300-v4"


def read(d, k):
    return json.loads((d / (k + ".json")).read_bytes())


def process(r):
    src = DATA[r["group"]] / r["name"]
    prev = old / r["id"]
    d = base / r["id"]
    if (d / "origin.json").exists():
        return
    pkg, res = isolated(src, True)
    orig = read(prev, "01_package")

    def identity(p):
        return [(x["path"], x.get("sha256")) for x in p["files"]]

    assert identity(pkg) == identity(orig)
    meta = read(prev, "scan_manifest")
    policy = Policy.model_validate_json((ROOT / "configs/policy.json").read_bytes())
    req = read(prev, "03_request")
    review = read(prev, "03_review")
    same = (
        pkg == orig == req["package"]
        and digest(PROMPT) == meta["prompt_sha256"]
        and req["policy"] == policy.model_dump()
        and not res["resources"]
        and review["status"] == "complete"
        and not review.get("partial_context")
    )
    if not res["resources"] and read(prev, "02_resources")["resources"]:
        same = False
    if res["resources"]:
        fresh = res["resources"]
        no_visual = not any(
            "_preview" in x
            for item in fresh
            for x in [item.get("detail", {})]
            + item.get("detail", {}).get("embedded", [])
        )
        same = (
            pkg == orig == req["package"]
            and digest(PROMPT) == meta["prompt_sha256"]
            and req["policy"] == policy.model_dump()
            and no_visual
            and fresh == req["resources"]["resources"]
            and review["status"] == "complete"
            and not review.get("partial_context")
        )
    if same:
        d.mkdir(exist_ok=True)
        origin = "online300-v3"
    else:
        if not (d / "scan_manifest.json").exists():
            result = scan(src, d)
            print("fresh", result["status"], result["errors"][:1], flush=True)
        origin = "online300-v4"
    (d / "origin.json").write_text(json.dumps(dict(source=origin)))


if __name__ == "__main__":
    os.umask(0o077)
    rows = samples()
    rows.sort(
        key=lambda r: (
            not read(old / r["id"], "04_decision")["errors"],
            not read(old / r["id"], "04_decision")["issues"],
        )
    )
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(process, rows))
    print("finished")
