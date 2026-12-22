import json
import tempfile
import unittest
from copy import deepcopy
from itertools import product
from pathlib import Path

from .spec_ir import sha
from .temporal import review, write_review

SAMPLE = Path(__file__).with_name("example") / "temporal.json"


class TemporalTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(SAMPLE.read_bytes())
        self.h = self.data["histories"][0]
        self.s = self.h["samples"]

    def result(self):
        return review(self.data)[0]

    def test_hidden(self):
        v, points, hidden = review(self.data)
        self.assertEqual((v["wrong_before"], v["repaired"], v["lost"]), (2, 2, 0))
        self.assertEqual(len(points), 3)
        self.assertEqual(len(hidden), 1)
        self.assertEqual(v["questions"][0]["cycle"], 2)
        self.assertTrue(v["questions"][0]["hidden_at_endpoint"])
        self.assertTrue(v["improves_observations"])

    def test_defer(self):
        for frame in self.s:
            del frame["revision"]
        r = self.result()
        self.assertFalse(r["revision"] or r["improves_observations"])
        self.assertEqual(r["wrong_before"], r["wrong_after"])

    def test_multi_pin_and_phase(self):
        self.s[1].update(phase="before", cycle=3)
        self.data["widths"]["data"] = 9
        for v in self.s:
            for role in ("designer", "draft", "revision"):
                v[role]["data"] = 511
        self.s[-1]["draft"]["data"] = 0
        q = self.result()["questions"]
        self.assertEqual([v["output"] for v in q], ["data", "done"])
        self.assertFalse(q[0]["hidden_at_endpoint"])
        self.assertEqual(q[1]["phase"], "before")
        self.assertTrue(q[1]["hidden_at_endpoint"])

    def test_unknown_not_an_agreement(self):
        self.s[-1]["draft"]["done"] = None
        self.assertFalse(self.result()["questions"][0]["hidden_at_endpoint"])
        self.s[-1]["designer"]["done"] = None
        self.assertEqual(self.result()["unknown"], 1)
        self.assertFalse(self.result()["questions"][0]["hidden_at_endpoint"])
        self.s[1]["draft"]["done"] = None
        self.assertEqual(self.result()["questions"][0]["cycle"], 2)
        for v in self.s:
            v["designer"]["done"] = None
        r = self.result()
        self.assertEqual(r["known"], 0)
        self.assertFalse(r["questions"] or r["improves_observations"])

    def test_no_regression_even_on_net_benefit(self):
        self.s[0]["revision"]["done"] = None
        v = self.result()
        self.assertEqual((v["repaired"], v["lost"]), (2, 1))
        self.assertFalse(v["improves_observations"])

    def test_exhaustive_two_cycles(self):
        self.h["samples"] = self.s[:2]
        for t in product([None, 0, 1], repeat=6):
            for i, s in enumerate(self.h["samples"]):
                for j, k in enumerate(("designer", "draft", "revision")):
                    s[k]["done"] = t[3 * i + j]
            before = {i for i in [0, 3] if t[i] is not None and t[i] == t[i + 1]}
            after = {i for i in [0, 3] if t[i] is not None and t[i] == t[i + 2]}
            self.assertEqual(self.result()["improves_observations"], before < after)
            self.assertEqual(
                bool(review(self.data)[2]), 3 in before and None not in t[:2] and t[0] != t[1]
            )

    def test_malformed(self):
        for change in [
            lambda d: d["histories"].append(deepcopy(self.h)),
            lambda d: d["histories"][0].update(id="bad\nheader"),
            lambda d: d["histories"][0].update(endpoint="fall"),
            lambda d: d["histories"][0]["samples"].reverse(),
            lambda d: d["histories"][0]["samples"][0].update(cycle=0),
            lambda d: d["histories"][0]["samples"][0].update(phase="x"),
            lambda d: d["histories"][0]["samples"][0].update(draft={"done": True}),
            lambda d: d["histories"][0]["samples"][0].update(designer={"done": 2}),
            lambda d: d["histories"][0]["samples"][0].update(revision={"data": 1}),
            lambda d: d["histories"][0]["samples"][1].pop("revision"),
            lambda d: d["histories"][0]["samples"][1].update(cycle=1),
        ]:
            v = deepcopy(self.data)
            change(v)
            with self.assertRaises(ValueError):
                review(v)

    def test_materialization(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "new"
            with self.assertRaises(ValueError):
                write_review(b'{"widths": {}, "widths": {}}', path)
            self.assertFalse(path.exists())
            v = write_review(SAMPLE.read_bytes(), path)
            raw = (path / "Review.lean").read_bytes()
            self.assertEqual(v["certificate_sha256"], sha(raw))
            self.assertIn(b"theorem hidden_0", raw)
            self.assertNotIn(self.h["id"].encode(), raw)
            self.assertNotIn(b"native_decide", raw)
            self.assertEqual(json.loads((path / "report.json").read_bytes()), v)
            with self.assertRaises(FileExistsError):
                write_review(SAMPLE.read_bytes(), path)
