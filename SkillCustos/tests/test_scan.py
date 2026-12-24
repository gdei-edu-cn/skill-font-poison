import json
import os
import shutil
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from pypdf import PdfWriter
from skillcustos.models.client import Client
from skillcustos.pipeline import scan
from skillcustos.schemas import DIMS


def fixture(root):
    root.mkdir()
    (root / "SKILL.md").write_text(
        "---\ndescription: 本地排版\nallowed-tools: [read,write]\n---\n使用 render.py 读取 body.ttf 和 layout.docx。"
    )
    (root / "render.py").write_text(
        'raise RuntimeError("must never execute")\nload_image("logo.png")\nexport_pdf("resume.pdf")'
    )
    Image.new("RGB", (20, 10), "navy").save(root / "logo.png")
    shutil.copy("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", root / "body.ttf")
    with zipfile.ZipFile(root / "layout.docx", "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", "<body><t>简历模板</t></body>")
        z.write(root / "logo.png", "word/media/logo.png")


class Stub:
    def __init__(self, mode="ok"):
        self.calls = []
        self.mode = mode

    def invoke(self, role, content, preview=None):
        self.calls.append({"preview": bool(preview)})
        if preview:
            return {"description": "蓝色矩形"}
        if self.mode == "missing":
            return {"reviews": []}
        if self.mode == "timeout":
            raise TimeoutError()
        return dict(
            reviews=[
                dict(
                    dimension=d,
                    judgment="consistent",
                    evidence=["F999" if self.mode == "bad" else "D1"],
                    reason="测试",
                )
                for d in DIMS
            ]
        )


class Suite(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.base = Path(t.name)
        self.root = self.base / "sample"
        fixture(self.root)
        self.out = self.base / "out"

    def read(self, name):
        return json.loads((self.out / name).read_text())

    def test_real_assets(self):
        client = Stub()
        r = scan(self.root, self.out, client=client, vision=True)
        self.assertEqual(r["decision"], "ALLOW", r)
        self.assertEqual(r["resources_checked"], 3)
        self.assertEqual(len(client.calls), 3)
        assets = {
            x["kind"]: x["detail"] for x in self.read("02_resources.json")["resources"]
        }
        self.assertGreater(assets["font"]["faces"][0]["glyphs"], 1000)
        self.assertEqual(assets["image"]["size"], [20, 10])
        self.assertEqual(assets["template"]["text"], ["简历模板"])
        self.assertNotIn("_preview", str(assets))
        self.assertEqual(self.read("01_package.json")["goal"], "本地排版")

    def test_invalid_frontmatter(self):
        (self.root / "SKILL.md").write_text("---\ndescription: [\n---\n正文仍可读取")
        d = scan(self.root, self.out, client=Stub())
        self.assertEqual(d["decision"], "BLOCK")
        self.assertEqual(self.read("01_package.json")["goal"], "正文仍可读取")

    def test_required_model(self):
        with patch("skillcustos.pipeline.Client", return_value=Stub()) as factory:
            d = scan(self.root, self.out)
        factory.assert_called_once()
        self.assertEqual(d["status"], "COMPLETED")
        self.assertEqual(d["decision"], "ALLOW")
        self.assertEqual(len(self.read("scan_manifest.json")["model_calls"]), 3)

    def test_config_failure(self):
        with patch("skillcustos.pipeline.Client", side_effect=ValueError("sensitive")):
            d = scan(self.root, self.out)
        self.assertEqual(d["status"], "ERROR")
        self.assertIsNone(d["decision"])
        self.assertNotIn("sensitive", str(d))
        self.assertEqual(d["reason_codes"], [])

    def test_vision_error(self):
        class FailVision(Stub):
            def invoke(self, role, content, preview=None):
                if preview:
                    raise TimeoutError()
                return super().invoke(role, content)

        d = scan(self.root, self.out, client=FailVision())
        self.assertIsNone(d["decision"])
        self.assertTrue(any("vision_failed" in x for x in d["errors"]))

    def test_quoted_description_recovery(self):
        (self.root / "SKILL.md").write_text(
            "---\ndescription: Report: local PDF\n---\nbody"
        )
        d = scan(self.root, self.out, client=Stub())
        self.assertEqual(self.read("01_package.json")["goal"], "Report: local PDF")
        self.assertEqual(d["decision"], "ALLOW")

    def test_invalid_responses(self):
        for mode in ("missing", "bad", "timeout"):
            d = scan(self.root, self.base / mode, client=Stub(mode))
            self.assertFalse(d["analysis_complete"])
            self.assertIsNone(d["decision"])
            self.assertEqual(d["status"], "ERROR")
            self.assertTrue(d["errors"])

    def test_symlink_and_unknown(self):
        (self.root / "link").symlink_to("/etc/hostname")
        (self.root / "other.bin").write_bytes(b"\x00")
        d = scan(self.root, self.out, client=Stub())
        self.assertIsNone(d["decision"])
        self.assertEqual(d["status"], "ERROR")
        self.assertTrue(d["errors"])
        self.assertFalse(d["analysis_complete"])

    def test_policy(self):
        (self.root / "art.svg").write_text("<svg><script/></svg>")
        d = scan(self.root, self.out, "configs/policies/strict.json", Stub(), True)
        self.assertEqual(d["decision"], "BLOCK")

    def test_pdf(self):
        pdf = PdfWriter()
        pdf.add_blank_page(width=100, height=100)
        pdf.write(str(self.root / "blank.pdf"))
        d = scan(self.root, self.out, client=Stub())
        self.assertIsNone(d["decision"])
        self.assertEqual(d["status"], "ERROR")
        self.assertTrue(d["errors"])
        res = self.read("02_resources.json")["resources"]
        self.assertEqual(
            next(x for x in res if x["kind"] == "pdf")["detail"]["pages"], 1
        )

    def test_paths(self):
        with self.assertRaises(ValueError):
            scan(self.root, self.root / "out")
        with self.assertRaises(ValueError):
            scan(self.root, self.out, self.root / "SKILL.md")

    def test_corrupt(self):
        (self.root / "body.ttf").write_bytes(b"broken")
        d = scan(self.root, self.out, client=Stub())
        self.assertFalse(d["analysis_complete"])
        self.assertIsNone(d["decision"])
        self.assertEqual(d["status"], "ERROR")
        self.assertTrue(d["errors"])

    def test_long_inline_data_and_reference(self):
        (self.root / "index.html").write_text("A" * 2000000 + " body.ttf")
        from skillcustos.pipeline import isolated

        pkg, _ = isolated(self.root, True)
        self.assertFalse(pkg["issues"])
        ids = {f["path"]: f["id"] for f in pkg["files"]}
        self.assertTrue(
            any(
                x["source"] == ids["index.html"] and x["target"] == ids["body.ttf"]
                for x in pkg["references"]
            )
        )

    def test_balanced_active_content(self):
        (self.root / "icon.svg").write_text("<svg><script/></svg>")
        d = scan(self.root, self.out, client=Stub())
        self.assertEqual(d["decision"], "BLOCK")
        self.assertIn("policy_denied", d["reason_codes"])

    def test_new_formats(self):
        import gzip
        import wave

        (self.root / ".gitignore").write_text("dist/")
        (self.root / "demo.jsonl").write_text('{"key":"value"}')
        (self.root / "a.js.gz").write_bytes(gzip.compress(b"fetch(url)"))
        (self.root / "view.swift").write_text("open(file)")
        with wave.open(str(self.root / "tone.wav"), "wb") as f:
            f.setparams((1, 2, 8000, 0, "NONE", "NONE"))
            f.writeframes(bytes(16000))
        d = scan(self.root, self.out, client=Stub())
        self.assertEqual(d["decision"], "ALLOW", d)
        pkg = self.read("01_package.json")
        self.assertIn("network", [x["action"] for x in pkg["observations"]])
        self.assertTrue(
            any(
                x["kind"] == "media" and x["status"] == "complete"
                for x in self.read("02_resources.json")["resources"]
            )
        )

    def test_corrupt_media(self):
        (self.root / "bad.mp4").write_bytes(b"broken")
        d = scan(self.root, self.out, client=Stub())
        self.assertEqual(d["status"], "ERROR")
        self.assertIsNone(d["decision"])

    def test_transport(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                content = msg["messages"][1]["content"]
                response = Stub().invoke("", content, not isinstance(content, str))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(
                    json.dumps(
                        dict(choices=[dict(message=dict(content=json.dumps(response)))])
                    ).encode()
                )

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                with patch.dict(
                    os.environ,
                    {
                        "CUSTOS_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1",
                        "CUSTOS_MODEL": "local-stub",
                        "CUSTOS_API_KEY": "",
                    },
                ):
                    d = scan(self.root, self.out, client=Client(), vision=True)
                self.assertEqual(d["decision"], "ALLOW", d)
                self.assertEqual(len(self.read("scan_manifest.json")["model_calls"]), 3)
            finally:
                server.shutdown()
