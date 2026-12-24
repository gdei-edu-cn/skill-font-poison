import hashlib
import importlib.metadata
import json
import subprocess
import sys
import time
from pathlib import Path

from .layer3.review import PROMPT, enrich, semantic
from .layer4.verify import VERIFY_PROMPT, adjudicate
from .models.client import Client
from .schemas import Policy

BASE = Path(__file__).resolve().parent


def isolated(root, vision):
    cmd = [
        "bwrap",
        "--unshare-all",
        "--die-with-parent",
        "--new-session",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--tmpfs",
        "/tmp",
        "--chdir",
        "/tmp",
    ]
    for p in dict.fromkeys(["/usr", "/lib", "/lib64", sys.base_prefix, sys.prefix]):
        if p == "/" or p == "/usr" and sys.prefix == "/usr":
            continue
        if Path(p).exists():
            cmd += ["--ro-bind", p, p]
    # Expose only the modules required by the isolated parser, never the project parent.
    for name in ("__init__.py", "worker.py", "layer1", "layer2"):
        path = str(BASE / name)
        cmd += ["--ro-bind", path, path]
    cmd += [
        "--ro-bind",
        str(root),
        "/input",
        sys.executable,
        "-I",
        "-B",
        "-m",
        "skillcustos.worker",
        "/input",
        "vision" if vision else "static",
    ]
    proc = subprocess.run(
        cmd,
        env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
        capture_output=True,
        timeout=50,
    )
    if proc.returncode:
        raise RuntimeError("worker exit " + str(proc.returncode))
    return json.loads(proc.stdout)


def canonical(obj):
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, indent=2)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def scan(root, out, policy_path=None, client=None, vision=True):
    start = time.monotonic()
    root = Path(root).resolve(strict=True)
    out = Path(out).resolve()
    if not root.is_dir() or out.is_relative_to(root):
        raise ValueError("output must be outside input")
    pp = Path(policy_path or BASE / "configs" / "policy.json").resolve(strict=True)
    if pp.is_relative_to(root):
        raise ValueError("policy must be independent from package")
    policy = Policy.model_validate_json(pp.read_bytes())
    config_error = None
    if client is None:
        try:
            client = Client()
        except Exception as exc:
            config_error = "model_config_" + type(exc).__name__
    out.mkdir(mode=0o700, parents=True, exist_ok=False)

    def save(name, obj):
        (out / (name + ".json")).write_text(
            json.dumps(obj, indent=2, ensure_ascii=False) + "\n",
            encoding="utf8",
            errors="backslashreplace",
        )

    try:
        pkg, res = isolated(root, vision)
    except (RuntimeError, subprocess.TimeoutExpired, OSError, ValueError) as exc:
        pkg = dict(
            files=[],
            observations=[],
            references=[],
            documents=[],
            goal="",
            declared_actions=[],
            issues=[
                "parser failure: "
                + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__)
            ],
        )
        res = {"resources": []}
    enrich(res, client, policy.require_vision or vision)
    save(
        "coverage",
        dict(
            files=[{k: f[k] for k in ("id", "kind", "status")} for f in pkg["files"]],
            resource_status=[
                {"id": r["id"], "file": r["file"], "status": r["status"]}
                for r in res["resources"]
            ],
            inventory_issues=pkg["issues"],
        ),
    )
    save("01_package", pkg)
    save("02_resources", res)
    req, review = semantic(
        pkg,
        res,
        policy,
        client if any(d["id"] == "D1" for d in pkg["documents"]) else None,
    )
    if config_error:
        review["reason"] = config_error
    save("03_request", req)
    save("03_review", review)
    result = adjudicate(pkg, res, review, policy, req, client)
    save("04_decision", result)
    save(
        "scan_manifest",
        dict(
            version=importlib.metadata.version("skillcustos"),
            policy_sha256=digest(policy.model_dump()),
            inventory_sha256=digest(pkg["files"]),
            prompt_sha256=digest(PROMPT),
            confirmation_prompt_sha256=digest(VERIFY_PROMPT),
            model_calls=client.calls if client else [],
            runtime_seconds=round(time.monotonic() - start, 3),
            vision_requested=vision,
        ),
    )
    lines = [
        "# SkillCustos · " + (result["decision"] or result["status"]),
        "",
        "仅提供安装审查建议，未执行目标或实施阻断。",
        f"文件 {len(pkg['files'])} 个，资源结构检查完成 {res['complete']}/{res['total']}，语义审查 {review['status']}。",
        "",
        "## 五维判断",
        "",
    ] + ["- " + r["dimension"] + " — " + r["judgment"] for r in review["reviews"]]
    lines += [
        "",
        "## 裁决依据",
        "",
        "详见 04_decision.json，证据编号对应前两层报告。",
        "",
    ]
    lines.append("扫描异常 · " + (", ".join(result["errors"]) or "无"))
    lines.append("拒绝原因代码 · " + (", ".join(result["reason_codes"]) or "无"))
    for k in ["issues", "blocked", "semantic_blocks", "warnings"]:
        lines.append("- " + k + " · " + str(len(result[k])))
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    return result
