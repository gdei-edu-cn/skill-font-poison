import argparse
import json
import uuid

from skillcustos.pipeline import scan


def main():
    parser = argparse.ArgumentParser(prog="skillcustos")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("scan")
    sc.add_argument("path")
    sc.add_argument("--out", default="runs/" + uuid.uuid4().hex)
    sc.add_argument("--policy")
    sc.add_argument(
        "--llm",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    sc.add_argument(
        "--vision",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="send selected image previews (enabled by default); --no-vision for text only",
    )
    a = parser.parse_args()
    try:
        d = scan(
            a.path,
            a.out,
            a.policy,
            vision=a.vision,
        )
    except (ValueError, KeyError, OSError) as e:
        parser.error(str(e))
    print(
        json.dumps(
            {
                "out": a.out,
                "decision": d["decision"],
                "status": d["status"],
                "errors": d["errors"],
                "analysis_complete": d["analysis_complete"],
            }
        )
    )
    return {None: 4, "ALLOW": 0, "BLOCK": 3}[d["decision"]]


if __name__ == "__main__":
    raise SystemExit(main())
