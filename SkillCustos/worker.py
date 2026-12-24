import json
import resource
import sys
from pathlib import Path


def main():
    resource.setrlimit(resource.RLIMIT_CPU, (30, 32))
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    from .layer1.analysis import analyze
    from .layer2.dispatcher import inspect

    pkg, blobs = analyze(Path(sys.argv[1]))
    result = json.dumps([pkg, inspect(pkg, blobs, sys.argv[2] == "vision")])
    if len(result) > 24 * 1024 * 1024:
        raise ValueError("report_limit")
    print(result)


if __name__ == "__main__":
    main()
