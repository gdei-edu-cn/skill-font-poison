import base64
import hashlib
import zipfile
from io import BytesIO
from pathlib import PurePosixPath

from defusedxml import ElementTree as XML
from fontTools.ttLib import TTCollection, TTFont
from PIL import Image
from pypdf import PdfReader

Image.MAX_IMAGE_PIXELS = 12000000


def font(data):
    stream = BytesIO(data)
    fonts = (
        TTCollection(stream, lazy=True).fonts
        if data.startswith(b"ttcf")
        else [TTFont(stream, lazy=True)]
    )
    if not 0 < len(fonts) <= 32:
        raise ValueError("collection")
    rows = []
    for face in fonts:
        rows.append(
            dict(
                family=(face["name"].getDebugName(1) or "")[:150],
                style=(face["name"].getDebugName(2) or "")[:100],
                glyphs=face["maxp"].numGlyphs,
                unicode_entries=len(face.getBestCmap() or {}),
                tables=sorted(face.reader.keys())[:128],
            )
        )
    return {"faces": rows, "scope": "metadata and character coverage"}


def image(data, preview):
    with Image.open(BytesIO(data)) as im:
        if im.width * im.height > Image.MAX_IMAGE_PIXELS:
            raise ValueError()
        im.load()
        out = dict(
            format=im.format,
            size=list(im.size),
            mode=im.mode,
            frames=getattr(im, "n_frames", 1),
        )
        if out["frames"] != 1:
            n = out["frames"]
            if n > 36 or n * im.width * im.height > 96000000:
                raise ValueError("animation budget")
            cols = min(6, n)
            sheet = Image.new("RGB", (cols * 192, ((n + cols - 1) // cols) * 192))
            for i in range(n):
                im.seek(i)
                frame = im.convert("RGB")
                frame.thumbnail((192, 192))
                sheet.paste(frame, (192 * (i % cols), 192 * (i // cols)))
            im = sheet
            out["scope"] = "contact sheet of all frames"
        if preview:
            im.thumbnail((768, 768))
            buf = BytesIO()
            im.convert("RGB").save(buf, format="JPEG", quality=80)
            out["_preview"] = base64.b64encode(buf.getvalue()).decode()
        return out


def svg(data):
    root = XML.fromstring(data)
    if root.tag.split("}")[-1] != "svg":
        raise ValueError()
    return dict(
        text=" ".join(root.itertext())[:1000],
        actions=sorted(
            {
                "external_reference"
                for el in root.iter()
                for v in el.attrib.values()
                if v.startswith(("http:", "https:", "//"))
            }
            | {
                "active_content"
                for el in root.iter()
                if el.tag.split("}")[-1] == "script"
            }
        ),
    )


def pdf(data):
    r = PdfReader(BytesIO(data), strict=True)
    if r.is_encrypted:
        raise ValueError()
    pages = len(r.pages)
    texts = [r.pages[i].extract_text()[:500] for i in range(min(pages, 10))]
    return dict(
        pages=pages,
        text=texts,
        partial=pages > 10 or not all(t.strip() for t in texts),
        scope="text only",
    )


def container(data, kind, preview):
    parts = []
    text = []
    actions = set()
    children = []
    partial = False
    types = set()
    with zipfile.ZipFile(BytesIO(data)) as z:
        infos = z.infolist()
        if len(infos) > 750 or sum(x.file_size for x in infos) > 48 * 1024 * 1024:
            raise ValueError()
        for info in infos:
            if info.is_dir():
                continue
            p = info.filename
            if p in parts or p.startswith("/") or ".." in PurePosixPath(p).parts:
                raise ValueError()
            parts.append(p)
            if kind == "archive":
                continue
            b = z.read(info)
            if p in ("word/document.xml", "ppt/presentation.xml", "xl/workbook.xml"):
                types.add(p)
            if p.endswith((".xml", ".rels")):
                root = XML.fromstring(b)
                for el in root.iter():
                    if el.get("TargetMode") == "External":
                        actions.add("external_reference")
                    if el.tag.split("}")[-1] == "t" and el.text and len(text) < 40:
                        text.append(el.text[:100])
            else:
                entry = dict(path=p, sha256=hashlib.sha256(b).hexdigest())
                if p.lower().endswith(
                    (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tiff", ".tif")
                ):
                    entry.update(image(b, preview))
                elif p.lower().endswith((".ttf", ".woff", ".woff2", ".otf")):
                    entry.update(font(b))
                elif p.lower().endswith(".svg"):
                    entry.update(svg(b))
                else:
                    entry["partial"] = True
                    if p.lower().endswith("vbaproject.bin"):
                        actions.add("active_content")
                actions.update(entry.get("actions", []))
                partial |= bool(entry.get("partial"))
                children.append(entry)
        if kind == "template" and ("[Content_Types].xml" not in parts or not types):
            raise ValueError()
    return dict(
        parts=parts,
        embedded=children,
        text=text,
        actions=sorted(actions),
        partial=partial or kind == "archive",
        scope="OOXML text, relationships, embedded assets"
        if kind == "template"
        else "listing only",
    )
