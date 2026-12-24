"""One pooled full-model run, never assign a decision to an error."""

import json
import os
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from frozen300 import DATA, ROOT, samples
from skillcustos.pipeline import scan

base = ROOT / "runs/online300-v3"
rows = samples()
assert len(rows) == len({r["id"] for r in rows}) == 300
assert Counter(r["group"] for r in rows) == {"case": 100, "control": 200}


def read(p):
    return json.loads(p.read_bytes())


def one(r):
    d = base / r["id"]
    if (d / "scan_manifest.json").exists():
        return
    if d.exists():
        raise RuntimeError("partial run")
    result = scan(DATA[r["group"]] / r["name"], d)
    original = read(ROOT / "runs/pooled300" / r["id"] / "package.json")
    actual = read(d / "01_package.json")

    def identity(pkg):
        return [(x["path"], x.get("sha256")) for x in pkg["files"]]

    assert identity(original) == identity(actual)
    print(result["status"], str(result["errors"])[:100], flush=True)


def summary():
    totals = {g: Counter(ALLOW=0, BLOCK=0, ERROR=0) for g in ("case", "control")}
    for r in rows:
        d = base / r["id"]
        if not (d / "scan_manifest.json").exists():
            continue
        z = read(d / "04_decision.json")
        calls = read(d / "scan_manifest.json")["model_calls"]
        c = totals[r["group"]]
        if z["status"] == "ERROR":
            assert z["decision"] is None
            c["ERROR"] += 1
        else:
            assert any(x["kind"] == "review" and x["success"] for x in calls)
            c[z["decision"]] += 1
            c.update(z["reason_codes"])
        c["calls"] += len(calls)
        c["successful_calls"] += sum(x["success"] for x in calls)
        c["total"] += 1
    print(totals)
    (base / "summary.json").write_text(json.dumps(totals, indent=2) + "\n")


if __name__ == "__main__":
    os.umask(0o077)
    base.mkdir(exist_ok=True)
    if "--run" in sys.argv:
        with ThreadPoolExecutor(5) as pool:
            list(pool.map(one, rows[:5]))
            if all(
                read(base / r["id"] / "04_decision.json")["status"] == "ERROR"
                for r in rows[:5]
            ):
                raise RuntimeError("service unavailable")
            list(pool.map(one, rows[5:]))
    summary()
