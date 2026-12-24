import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from skillcustos.layer4.verify import adjudicate
from skillcustos.pipeline import scan
from skillcustos.schemas import DIMS, Policy
from test_scan import Stub, fixture


class Verification(TestCase):
    def check(self, finding, ids=["D1"], deny=False):
        pkg = dict(
            documents=[dict(id="D1", source="F1")],
            files=[dict(id="F1")],
            references=[],
            observations=[dict(id="E1", action="process", basis="ast_call")],
            issues=[],
        )
        res = dict(resources=[], total=0, complete=0)
        policy = Policy(
            name="balanced",
            decision_mode="balanced",
            require_vision=False,
            description="",
            deny=["process"] if deny else [],
        )
        client = Mock()
        client.invoke.return_value = dict(finding=finding, evidence=ids, reason="test")
        review = dict(
            status="complete",
            reviews=[
                dict(dimension=x, judgment="conflict", evidence=["D1"]) for x in DIMS
            ],
        )
        z = adjudicate(
            pkg, res, review, policy, dict(policy=policy.model_dump()), client
        )
        if deny:
            client.invoke.assert_not_called()
        return z

    def test_secondary_evidence(self):
        self.assertEqual(self.check("supported")["decision"], "BLOCK")
        self.assertEqual(self.check("insufficient")["decision"], "ALLOW")
        self.assertIsNone(self.check("insufficient", ["D99"])["decision"])
        self.assertEqual(self.check("insufficient", deny=True)["decision"], "BLOCK")

    def test_assets(self):
        with TemporaryDirectory() as td:
            root = Path(td) / "skill"
            fixture(root)
            for i in range(10):
                (root / f"{i}.png").write_bytes((root / "logo.png").read_bytes())
            with zipfile.ZipFile(root / "layout.docx", "a") as z:
                for i in range(5):
                    z.write(root / "logo.png", f"word/media/test{i}.png")
            (root / "example.env").write_text("EXAMPLE=withheld_value")
            c = Stub()
            out = Path(td) / "results"
            result = scan(root, out, client=c)
            self.assertEqual(result["decision"], "ALLOW")
            self.assertNotIn("withheld_value", (out / "03_request.json").read_text())
            self.assertEqual(sum(x["preview"] for x in c.calls), 17)
