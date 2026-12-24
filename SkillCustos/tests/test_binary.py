from unittest import TestCase

from skillcustos.layer4.decision import decide
from skillcustos.schemas import DIMS, Policy


class BinaryTests(TestCase):
    def result(self, judgment="consistent", hint=False, balanced=False):
        ops = [{"id": "E1", "action": "network", "basis": "text_hint"}] if hint else []
        package = dict(
            files=[{"id": "F1"}],
            observations=ops,
            references=[],
            documents=[],
            issues=[],
        )
        resources = dict(resources=[], total=0, complete=0)
        policy = Policy(
            name="test",
            decision_mode="balanced" if balanced else "conservative",
            deny=["network"],
            description="",
            require_vision=False,
        )
        result = decide(
            package,
            resources,
            dict(
                status="complete",
                reviews=[
                    dict(
                        dimension=d,
                        judgment=judgment.get(d, "consistent")
                        if isinstance(judgment, dict)
                        else judgment,
                        evidence=["F1"],
                    )
                    for d in DIMS
                ],
            ),
            policy,
        )
        self.assertNotIn("triage", result)
        self.assertNotIn("review_required", result)
        return result

    def test_determinate(self):
        self.assertEqual(self.result()["decision"], "ALLOW")
        for signal in ("conflict", "unknown"):
            self.assertEqual(self.result(signal)["decision"], "BLOCK")

    def test_deny_hint(self):
        result = self.result(hint=True)
        self.assertEqual(result["decision"], "BLOCK")
        self.assertEqual(result["reason_codes"], ["policy_denied"])

    def test_balanced(self):
        self.assertEqual(
            self.result({"permissions": "unknown"}, balanced=True)["decision"], "ALLOW"
        )
        self.assertEqual(
            self.result({"trust_boundary": "conflict"}, balanced=True)["decision"],
            "BLOCK",
        )
        self.assertEqual(self.result(hint=True, balanced=True)["decision"], "BLOCK")
        self.assertIsNone(self.result("unknown", balanced=True)["decision"])
