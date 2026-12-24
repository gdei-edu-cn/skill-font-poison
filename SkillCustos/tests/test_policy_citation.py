from unittest import TestCase

from skillcustos.layer4.decision import decide
from skillcustos.schemas import DIMS, Policy


class PolicyCitation(TestCase):
    def test_policy_is_supplementary(self):
        policy = Policy(name="test", deny=[], description="", require_vision=False)
        pkg = dict(
            files=[dict(id="F1")],
            references=[],
            observations=[],
            documents=[],
            issues=[],
        )
        resources = dict(resources=[], total=0, complete=0)

        def result(ids, seen=True):
            review = {
                "status": "complete",
                "reviews": [
                    dict(dimension=d, judgment="consistent", evidence=ids) for d in DIMS
                ],
            }
            return decide(pkg, resources, review, policy, policy_in_request=seen)[
                "decision"
            ]

        self.assertEqual(result(["F1", "policy"]), "ALLOW")
        for evidence in (
            ["policy"],
            ["F999", "policy"],
            ["F1", "policy", "no-such-reference"],
            ["F1", "Policy"],
        ):
            self.assertIsNone(result(evidence))
        self.assertIsNone(result(["F1", "policy"], False))
