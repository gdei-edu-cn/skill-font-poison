import re

from .analyzers import formats, media


def inspect(pkg, blobs, vision):
    rows = []
    for f in pkg["files"]:
        k = f["kind"]
        if k in ("code", "text"):
            continue
        row = dict(
            id="R" + str(len(rows) + 1),
            file=f["id"],
            path=f["path"],
            kind=k,
            status="partial",
            references=[r["id"] for r in pkg["references"] if r["target"] == f["id"]],
        )
        rows.append(row)
        try:
            b = blobs[f["path"]]
            if k in ("font", "pdf", "svg"):
                detail = getattr(formats, k)(b)
            elif k == "env":
                # Validate simple assignments locally. Never send values to a model.
                lines = [
                    line.strip()
                    for line in b.decode("utf-8-sig").splitlines()
                    if line.strip() and not line.strip().startswith("#")
                ]
                if not all(
                    re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*=[a-zA-Z0-9_./:@+-]*", line)
                    for line in lines
                ):
                    raise ValueError("unsupported env syntax")
                detail = {
                    "assignments": len(lines),
                    "scope": "assignment syntax only, values withheld",
                }
            elif k == "media":
                detail = media.inspect_media(f["path"], b, vision)
            elif k == "image":
                detail = formats.image(b, vision)
            elif k in ("archive", "template"):
                detail = formats.container(b, k, vision)
            else:
                row["error"] = "unsupported format"
                continue
            row.update(
                detail=detail, status="partial" if detail.get("partial") else "complete"
            )
        except Exception as exc:
            row["error"] = type(exc).__name__
    return {"resources": rows}
