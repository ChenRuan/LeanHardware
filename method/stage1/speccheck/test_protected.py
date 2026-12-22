import unittest
from itertools import product

from .protected import assess, binding, guarded_editor_prompt
from .spec_ir import sha


class ProtectedTest(unittest.TestCase):
    def setUp(self):
        self.brief = (
            "Request is sampled at a rising edge.\nDo not grant a disabled request.\n"
        )
        self.protocol = "Drive before rise. Sample after rise."
        self.drives = {"a": [{"req": 1, "enabled": 0}, {"enabled": 1, "req": 1}]}
        self.samples = [
            dict(
                cycle=t,
                phase=p,
                designer={"grant": int(t == 2)},
                draft={"grant": 0},
                revision={"grant": int(t == 2)},
            )
            for t in (1, 2)
            for p in ("before", "rise", "fall")
        ]
        self.data = {
            "widths": {"grant": 1},
            "histories": [dict(id="a", endpoint="rise", samples=self.samples)],
        }
        self.rule = dict(
            history="a", cycle=1, phase="rise", pin="grant", value=0, lines=[2]
        )
        self.plan = dict(
            **binding(self.brief, self.protocol, self.drives), rules=[self.rule]
        )

    def audit(self):
        return assess(self.brief, self.protocol, self.data, self.drives, self.plan)

    def preflight(self):
        return guarded_editor_prompt(
            self.brief, self.protocol, "prior", self.data, self.drives, self.plan
        )

    def test_clean(self):
        obj, src = self.audit()
        self.assertTrue(obj["allow_revision"])
        self.assertEqual(obj["certificate_sha256"], sha(src))
        self.assertNotIn(self.brief, src)
        self.assertIn("theorem adoption_ok", src)
        self.assertIn("designer", self.preflight()[1])

    def test_counterexample_overrides_apparent_gain(self):
        self.samples[1]["designer"]["grant"] = 1
        self.samples[1]["revision"]["grant"] = 1
        verdict, prompt = self.preflight()
        self.assertTrue(verdict["temporal"]["improves_observations"])
        self.assertFalse(verdict["allow_revision"])
        self.assertIsNone(prompt)
        self.assertEqual(verdict["conflicts"], [dict(self.rule, observed=1)])
        self.assertEqual(len(verdict["revision_violations"]), 1)

    def test_shared_wrong_assumption(self):
        for sample in self.samples:
            sample["draft"] = sample["designer"].copy()
        self.rule["value"] = 1
        verdict, prompt = self.preflight()
        self.assertFalse(verdict["designer_consistent"])
        self.assertFalse(verdict["temporal"]["questions"])
        self.assertIsNone(prompt)

    def test_missing_response_is_not_a_conflict(self):
        self.samples[1]["designer"]["grant"] = None
        report, prompt = self.preflight()
        self.assertIsNone(prompt)
        self.assertEqual(report["unanswered"], [self.rule])
        self.assertFalse(report["conflicts"])
        self.assertFalse(report["allow_revision"])

    def test_missing_revision_can_only_request_review(self):
        for s in self.samples:
            del s["revision"]
        obj, prompt = self.preflight()
        self.assertTrue(obj["designer_consistent"])
        self.assertFalse(obj["allow_revision"])
        self.assertIsNotNone(prompt)

    def test_exhaustive(self):
        for required in (0, 1):
            self.rule["value"] = required
            for a, b, c in product((None, 0, 1), repeat=3):
                for name, value in zip(
                    ("designer", "draft", "revision"), (a, b, c), strict=True
                ):
                    self.samples[1][name]["grant"] = value
                v, _ = self.audit()
                self.assertEqual(v["designer_consistent"], a == required)
                # A separate sample improves unconditionally.
                self.assertEqual(v["allow_revision"], a == c == required)

    def test_bad_plan(self):
        for change in (
            {"cycle": 0},
            {"cycle": True},
            {"phase": "rising"},
            {"pin": "other"},
            {"lines": [0]},
            {"lines": [3]},
            {"lines": [True]},
            {"value": None},
            {"value": True},
            {"value": 2},
            {"history": "b"},
        ):
            self.plan["rules"] = [dict(self.rule, **change)]
            with self.assertRaises(ValueError):
                self.audit()
        for invalid in ([], [self.rule, self.rule]):
            self.plan["rules"] = invalid
            with self.assertRaises(ValueError):
                self.audit()

    def test_drift(self):
        old, _ = self.audit()
        self.rule["lines"] = [1, 2]
        new, _ = self.audit()
        self.assertNotEqual(old["plan_sha256"], new["plan_sha256"])
        self.assertEqual(old["data_sha256"], new["data_sha256"])
        for name in ("brief", "protocol", "drives"):
            original = getattr(self, name)
            setattr(self, name, {} if name == "drives" else "other")
            with self.assertRaisesRegex(ValueError, "changed"):
                self.audit()
            setattr(self, name, original)
