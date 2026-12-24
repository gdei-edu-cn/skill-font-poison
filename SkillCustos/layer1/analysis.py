import ast
import gzip
import io
import json
import posixpath
import re

import yaml

from .inventory import inventory

PATTERNS = {
    "network": r"\b(requests|httpx|urllib|fetch|curl|wget|socket|axios)\b",
    "process": r"\b(subprocess|os\.system|child_process|Popen)\b",
    "environment": r"\b(getenv|environ|process\.env)\b",
    "dynamic_load": r"\b(importlib|exec|eval)\b",
    "file_access": r"\b(open|read_text|read_bytes|readFile|load_font)\b",
    "write": r"\b(write|write_text|write_bytes|save|export_pdf)\b",
    "render": r"\b(render|truetype|draw|load_template|load_image)\b",
}


def read_header(raw):
    try:
        return yaml.safe_load(raw)
    except yaml.reader.ReaderError:
        # Only accept a losslessly reversible UTF-8/Latin-1 mixup.
        fixed = re.sub(
            r"[\xc2-\xf4][\x80-\xbf]{1,3}",
            lambda m: m[0].encode("latin1").decode("utf8"),
            raw,
        )
        if fixed == raw:
            raise
        return yaml.safe_load(fixed)
    except yaml.scanner.ScannerError:
        # An unquoted colon in a single-line plain description is common.
        fixed, n = re.subn(
            r"^description:[ \t]+([\w][^\n]*: [^\n]*)$",
            lambda m: "description: " + json.dumps(m[1], ensure_ascii=False),
            raw,
            flags=re.M,
        )
        if n != 1:
            raise
        return yaml.safe_load(fixed)


def analyze(root):
    files, blobs, gaps = inventory(root)
    paths = {f["path"]: f["id"] for f in files}
    refs = []
    ops = []
    docs = []
    goal = ""
    declared = []
    for f in files:
        p = f["path"]
        if p not in blobs or f["kind"] not in ("text", "code"):
            continue
        try:
            raw = blobs[p]
            if p.lower().endswith(".gz"):
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gz:
                    raw = gz.read(16 * 1024 * 1024 + 1)
                f["compression"] = "gzip"
            if len(raw) > 16 * 1024 * 1024:
                raise ValueError()
            text = raw.decode("utf-8-sig")
            if p == "SKILL.md":
                if not text.strip():
                    raise ValueError()
                meta = {}
                m = re.match(r"^---\s*\n(.*?)\n---[ \t]*\r?$", text, re.S | re.M)
                if m:
                    try:
                        meta = read_header(m[1]) or {}
                        if not isinstance(meta, dict):
                            raise ValueError()
                    except (ValueError, TypeError, RecursionError, yaml.YAMLError):
                        meta = {}
                        gaps.append(f["id"] + ": invalid frontmatter, preserved body")
                        f["status"] = "partial"
                goal = str(
                    meta.get("description") or text[m.end() if m else 0 :].strip()[:600]
                )[:1200]
                declared = [
                    str(meta[k])[:500]
                    for k in ("allowed-tools", "permissions", "capabilities")
                    if k in meta
                ]
                docs.append(
                    dict(
                        id="D1",
                        source=f["id"],
                        excerpt=text,
                        truncated=False,
                    )
                )
            elif p.lower().endswith(
                (
                    ".md",
                    ".rst",
                    ".txt",
                    ".html",
                    ".htm",
                    ".tpl",
                    ".jsonl",
                    ".srt",
                    ".tsv",
                )
            ):
                if (
                    sum(len(x["excerpt"]) for x in docs if x["id"] != "D1") + len(text)
                    <= 16 * 1024 * 1024
                ):
                    docs.append(
                        dict(
                            id="D_" + f["id"],
                            source=f["id"],
                            excerpt=text,
                            truncated=False,
                        )
                    )
                else:
                    gaps.append(f["id"] + ": supplemental text omitted")

            def record(line, source, basis):
                for action, pattern in PATTERNS.items():
                    if re.search(pattern, source):
                        ops.append(
                            dict(
                                id="E" + str(len(ops) + 1),
                                source=f["id"],
                                line=line,
                                action=action,
                                basis=basis,
                                expression=source[:120],
                            )
                        )

            if p.endswith((".py", ".py.gz")):
                tree = ast.parse(text)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call):
                        record(node.lineno, ast.unparse(node.func), "ast_call")
                    elif isinstance(node, ast.Attribute) and node.attr == "environ":
                        record(node.lineno, "os.environ", "ast_attribute")
            for i, line in enumerate(text.splitlines(), 1):
                if f["kind"] == "code" and not p.endswith(".py"):
                    record(i, line, "text_hint")
                for v in re.findall(r"""(?<![\w./@+-])[\w./@+-]+\.[\w]{1,12}""", line):
                    for path in dict.fromkeys(
                        [
                            posixpath.normpath(posixpath.join(posixpath.dirname(p), v)),
                            posixpath.normpath(v),
                        ]
                    ):
                        if path in paths and path != p:
                            refs.append(
                                dict(
                                    id="L" + str(len(refs) + 1),
                                    source=f["id"],
                                    target=paths[path],
                                    line=i,
                                    basis="literal",
                                )
                            )
                            break
                if len(ops) + len(refs) > 5000:
                    raise ValueError()
        except (
            OSError,
            EOFError,
            ValueError,
            TypeError,
            RecursionError,
            SyntaxError,
            yaml.YAMLError,
        ):
            gaps.append(f["id"] + ": incomplete text analysis")
            f["status"] = "partial"
    if not goal or not any(x["id"] == "D1" for x in docs):
        gaps.append("missing readable SKILL.md or goal")
    if any(x["id"] == "D1" for x in docs):
        docs.sort(key=lambda x: x["id"] != "D1")
    return dict(
        goal=goal,
        declared_actions=declared,
        files=files,
        documents=docs,
        references=refs,
        observations=ops,
        issues=gaps,
    ), blobs
