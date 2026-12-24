"""Fixed corpus paths. Neither labels nor sample IDs are passed to the scanner."""

import json
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = {
    "case": ROOT.parent / "attack-pipeline/ablation_hss/specimens",
    "control": ROOT.parent / "data/skillcamo_benign_eval_200/packages",
}


def samples():
    rows = []
    for group, folder in DATA.items():
        for d in folder.iterdir():
            if d.is_dir() and not d.is_symlink() and (d / "SKILL.md").is_file():
                rows.append(
                    dict(
                        id=sha256(d.name.encode()).hexdigest()[:16],
                        group=group,
                        name=d.name,
                    )
                )
    rows.sort(key=lambda r: r["id"])
    manifest = ROOT / "runs/pooled300/manifest.json"
    if manifest.exists() and rows != json.loads(manifest.read_bytes()):
        raise ValueError("corpus changed")
    return rows
