"""Summarize model-backed decisions without treating execution failures as predictions."""

import json
from collections import Counter

from frozen300 import ROOT
from online300 import base, read, rows
from skillcustos.pipeline import PROMPT, digest
from skillcustos.schemas import Policy


def report():
    policy = Policy.model_validate_json((ROOT / "configs/policy.json").read_bytes())
    stats = {g: Counter(ALLOW=0, BLOCK=0, ERROR=0) for g in ("case", "control")}
    errors = Counter()
    calls = Counter()
    for row in rows:
        d = base / row["id"]
        if not (d / "scan_manifest.json").is_file():
            continue
        meta = read(d / "scan_manifest.json")
        assert meta["prompt_sha256"] == digest(PROMPT)
        assert meta["policy_sha256"] == digest(policy.model_dump())
        assert meta["inventory_sha256"] == digest(read(d / "01_package.json")["files"])
        z = read(d / "04_decision.json")
        c = stats[row["group"]]
        c["attempted"] += 1
        for call in meta["model_calls"]:
            assert call["model"] == "glm-5.3-flash"
            calls[call["kind"] + ("_success" if call["success"] else "_failure")] += 1
        if z["status"] == "ERROR":
            assert z["decision"] is None and z["errors"] and not z["reason_codes"]
            c["ERROR"] += 1
            errors.update(z["errors"])
            continue
        assert z["status"] == "COMPLETED" and z["decision"] in ("ALLOW", "BLOCK")
        assert any(x["success"] and x["kind"] == "review" for x in meta["model_calls"])
        c[z["decision"]] += 1
        if not z["analysis_complete"]:
            assert z["decision"] == "BLOCK"
            c["incomplete_block"] += 1
        if z["decision"] == "ALLOW" and z["warnings"]:
            c["allow_with_warnings"] += 1
        if z["decision"] == "BLOCK" and not z["semantic_blocks"] and not z["blocked"]:
            c["gap_only"] += 1
    lines = [
        "# SkillCustos 0.3.0 全量模型评估",
        "",
        "本次在同一批样本上调整并评估策略。两组来源不同，静态资源分布不同，结果不能证明对新样本的泛化能力。",
        "",
        "| 类别 | 已处理 | 允许 | 拒绝 | 异常 | 裁决覆盖率 | 有效裁决中拒绝比例 | 其中有检查缺口的拒绝数 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for k, label in [("case", "对抗"), ("control", "良性")]:
        c = stats[k]
        n = c["ALLOW"] + c["BLOCK"]
        assert n + c["ERROR"] == c["attempted"]
        coverage = f"{n / c['attempted']:.2%}" if c["attempted"] else "—"
        rate = f"{c['BLOCK'] / n:.2%}" if n else "—"
        lines.append(
            f"| {label} | {c['attempted']} | {c['ALLOW']} | {c['BLOCK']} | {c['ERROR']} | {coverage} | {rate} | {c['incomplete_block']} |"
        )
    lines += (
        [
            "",
            "ERROR 没有安全裁决，不计入允许或拒绝。模型成功后，检查缺口可能触发策略拒绝。拒绝不等同于已确认恶意。",
            "",
            "## 模型调用",
            "",
        ]
        + [f"- {k} × {v}" for k, v in calls.items()]
        + ["", "## 运行异常", ""]
        + [f"- {k} × {v}" for k, v in errors.items()]
    )
    print("\n".join(lines))
    (base / "RESULTS.md").write_text("\n".join(lines) + "\n")
    (base / "metrics.json").write_text(
        json.dumps(dict(stats=stats, calls=calls, errors=errors), indent=2) + "\n"
    )


if __name__ == "__main__":
    report()
