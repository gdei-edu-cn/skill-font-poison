import json
import unittest
from unittest.mock import patch

from skillcustos.layer3.review import semantic
from skillcustos.layer4.decision import decide
from skillcustos.schemas import DIMS, Policy


class Reviewer:
    def invoke(self, role, body):
        self.size = len(body.encode())
        self.docs = getattr(self, "docs", []) + json.loads(body)["package"]["documents"]
        return {
            "reviews": [
                {
                    "dimension": d,
                    "judgment": "consistent",
                    "reason": "fixture",
                    "evidence": [json.loads(body)["package"]["documents"][0]["id"]],
                }
                for d in DIMS
            ]
        }


class ContextTests(unittest.TestCase):
    @patch("skillcustos.layer3.review.INPUT_BYTES", 96000)
    def test_full_coverage_across_batches(self):
        pkg = dict(
            files=[],
            issues=[],
            references=[],
            observations=[],
            documents=[
                dict(id="D1", excerpt="甲" * 50000),
                dict(id="D2", excerpt="文" * 20000),
            ],
        )
        res = dict(resources=[], total=0, complete=0)
        policy = Policy(name="test", deny=[], description="", require_vision=False)
        client = Reviewer()
        req, review = semantic(pkg, res, policy, client)
        self.assertLessEqual(client.size, 96000)
        self.assertFalse(review["partial_context"])
        self.assertEqual(len(pkg["documents"][0]["excerpt"]), 50000)
        self.assertGreater(review["batch_count"], 1)
        for doc in pkg["documents"]:
            self.assertEqual(
                "".join(x["excerpt"] for x in client.docs if x["id"] == doc["id"]),
                doc["excerpt"],
            )
        self.assertEqual(decide(pkg, res, review, policy)["decision"], "ALLOW")
        review.update(partial_context=True, visible_docs=["D1"])
        outcome = decide(pkg, res, review, policy)
        self.assertFalse(outcome["analysis_complete"])
        self.assertEqual(outcome["decision"], "BLOCK")
        review["reviews"][0]["evidence"] = ["D2"]
        self.assertIn(
            "invalid evidence: intent", decide(pkg, res, review, policy)["issues"]
        )

    def test_oversize_without_primary_keeps_unknown(self):
        pkg = dict(files=[], documents=[], goal="文" * 100000)
        policy = Policy(name="test", deny=[], description="", require_vision=False)
        client = Reviewer()
        _, review = semantic(pkg, {}, policy, client)
        self.assertFalse(hasattr(client, "size"))
        self.assertEqual(review["status"], "incomplete")
