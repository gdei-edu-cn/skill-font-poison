import hashlib
import os
import stat
from pathlib import Path

# Only regular files opened relative to directory descriptors. Never follow links.
MAX_FILE = 16 * 1024 * 1024
MAX_TOTAL = 96 * 1024 * 1024
TEXT = {
    ".jsonl",
    ".tsv",
    ".srt",
    ".lock",
    ".license",
    ".proto",
    ".md",
    ".txt",
    ".rst",
    ".json",
    ".yml",
    ".yaml",
    ".toml",
    ".csv",
    ".cfg",
    ".ini",
    ".xml",
    ".html",
    ".htm",
    ".css",
}
CODE = {
    ".swift",
    ".lua",
    ".glsl",
    ".tpl",
    ".py",
    ".js",
    ".ts",
    ".sh",
    ".bash",
    ".ps1",
    ".mjs",
    ".cjs",
    ".jsx",
    ".tsx",
    ".rb",
    ".go",
    ".rs",
}
TYPES = {
    "media": "wav mp3 mp4 m4a hdr",
    "font": "ttf otf woff woff2 ttc",
    "image": "png jpg jpeg webp gif bmp tiff tif ico apng",
    "svg": "svg",
    "template": "docx pptx xlsx dotx potx docm pptm xlsm",
    "pdf": "pdf",
    "archive": "zip",
}


def kind(path, b):
    suffix = Path(path).suffix.lower()
    expected = next((k for k, v in TYPES.items() if suffix[1:] in v.split()), None)
    magic = None
    if b.startswith((b"OTTO", b"wOFF", b"wOF2", b"ttcf", b"\0\1\0\0")):
        magic = "font"
    elif b.startswith(b"%PDF-"):
        magic = "pdf"
    elif b.startswith(b"PK\x03\x04"):
        magic = "template" if expected == "template" else "archive"
    elif b.startswith(
        (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"BM", b"II*\0", b"MM\0*")
    ) or (b.startswith(b"RIFF") and b[8:12] == b"WEBP"):
        magic = "image"
    elif b"<svg" in b[:600].lower() and suffix not in CODE | TEXT:
        magic = "svg"
    if magic or expected:
        return magic or expected, bool(magic and magic != expected)
    if (
        suffix == ".gz"
        and Path(path).with_suffix("").suffix.lower() in CODE
        and b.startswith(b"\x1f\x8b")
    ):
        return "code", False
    if b"\0" in b:
        return "unknown", False
    if suffix == ".env":
        return "env", False
    if suffix in CODE:
        return "code", False
    if suffix in TEXT or Path(path).name in {
        "LICENSE",
        "NOTICE",
        "THIRD_PARTY_LICENSE",
        ".gitignore",
        ".gitattributes",
        ".gitkeep",
    }:
        return "text", False
    return "unknown", False


def inventory(root):
    files = []
    blobs = {}
    total = 0
    issues = []
    visited = 0

    def fail(exc):
        raise exc

    for base, dirs, names, fd in os.fwalk(root, follow_symlinks=False, onerror=fail):
        visited += len(dirs) + len(names)
        if visited > 3000 or len(Path(base).relative_to(root).parts) > 24:
            raise ValueError("tree_limit")
        dirs.sort()
        for d in dirs[:]:
            if not stat.S_ISDIR(os.stat(d, dir_fd=fd, follow_symlinks=False).st_mode):
                issues.append(
                    "skipped directory link: " + str(Path(base, d).relative_to(root))
                )
                dirs.remove(d)
        for n in sorted(names):
            p = Path(base, n).relative_to(root).as_posix()
            f = dict(id=f"F{len(files) + 1}", path=p, status="partial", kind="unknown")
            files.append(f)
            try:
                st = os.stat(n, dir_fd=fd, follow_symlinks=False)
                if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                    raise ValueError("nonregular_or_link")
                if st.st_size > MAX_FILE or total + st.st_size > MAX_TOTAL:
                    raise ValueError("size_limit")
                with os.fdopen(
                    os.open(n, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd),
                    "rb",
                ) as stream:
                    if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                        raise ValueError("not_regular")
                    b = stream.read(MAX_FILE + 1)
                if len(b) != st.st_size:
                    raise ValueError("changed_size")
                total += len(b)
                k, mismatch = kind(p, b)
                f.update(
                    kind=k,
                    size=len(b),
                    sha256=hashlib.sha256(b).hexdigest(),
                    status="complete",
                )
                if mismatch:
                    issues.append(f["id"] + ": format mismatch")
                blobs[p] = b
            except (OSError, ValueError) as exc:
                f["error"] = type(exc).__name__
                issues.append(f["id"] + ": skipped file")
    return files, blobs, issues
