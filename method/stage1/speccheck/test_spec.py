"""Run with python -B -m unittest -v method.stage1.speccheck.test_spec. No external dependencies, no network."""

import unittest
from pathlib import Path

from .engine import analyze, intervention
from .proof import emit, numerals, validate
from .spec_ir import decode, domain, parse

P = dict(axes=dict(rst=[0, 1], s=[0, 1]), bits=dict(out=1, pc=32), frame="combinational")
TEXT = "When rst, drive 0.\nIn idle, clear pc.\n\n"
HERE = Path(__file__).resolve().parent


def rule(when=None, writes=None, line=1):
    return dict(
        when={} if when is None else when,
        set=dict(out=0) if writes is None else writes,
        lines=[line],
    )


def bundle(*rules):
    return dict(rules=list(rules), notes=[])


class Guard(unittest.TestCase):
    def test_duplicate_rejected(self):
        with self.assertRaises(ValueError):
            decode('{"k": {"v":3,"v":5}}')

    def test_invalid_output_input_line(self):
        for r in (
            rule(dict(s=True)),
            rule(dict(missing=1)),
            rule(dict(s=[])),
            rule(writes={}),
            rule(writes=dict(out=2)),
            rule(writes=dict(out=False)),
            rule(writes=dict(pc=-1)),
            rule(line=0),
            rule(line=3),
            rule(line=4),
            rule(line=True),
        ):
            with self.subTest(r=r), self.assertRaises(ValueError):
                parse(P, TEXT, bundle(r))

    def test_domain_limit(self):
        for p in (
            dict(P, bits={"s": 1}),
            dict(P, bits={"o": 65}),
            dict(P, axes={"k": [1, 1]}),
            dict(P, axes={"a": list(range(30)), "b": list(range(30))}),
        ):
            with self.assertRaises(ValueError):
                domain(p)

    def test_empty_is_not_complete(self):
        a = analyze(P, TEXT, bundle(), bundle())
        self.assertEqual(a["verdict"], "review")
        self.assertEqual(a["proposal"]["counts"]["incomplete"], 4)
        self.assertEqual(len(a["questions"][0]["alternatives"]), 2)

    def test_redundancy_not_conflict(self):
        a = bundle(rule(writes=dict(out=0, pc=0)), rule())
        r = analyze(P, TEXT, a, a)
        self.assertEqual(r["proposal"]["counts"]["unique"], 4)
        self.assertEqual(r["verdict"], "no_issue_in_slice")

    def test_contradiction_never_a_witness(self):
        a = bundle(rule(), rule(writes=dict(out=1)))
        p = bundle(rule(writes=dict(pc=1)))
        r = analyze(P, TEXT, p, a)
        self.assertEqual(r["evidence"]["counts"]["conflict"], 4)
        self.assertEqual(r["review"]["forward_counts"], {"blocked": 1})
        self.assertTrue(all(q["kind"] == "evidence_conflict" for q in r["questions"]))

    def test_partial_support_is_not_full(self):
        a = bundle(rule(), rule(dict(s=1), dict(out=1)))
        r = analyze(P, TEXT, bundle(rule()), a)
        self.assertEqual(r["review"]["forward_counts"], {"partial": 1})
        self.assertEqual(r["review"]["forward"][0]["usable"], 2)

    def test_scope_and_reverse(self):
        idle = rule(dict(rst=0, s=0), dict(pc=0), 2)
        extension = rule(dict(rst=0), dict(pc=0), 2)
        a = bundle(extension, rule())
        b = bundle(idle, rule())
        r = analyze(P, TEXT, a, b)
        self.assertEqual(r["review"]["forward"][0]["witness"]["x"], dict(rst=0, s=1))
        self.assertEqual(r["review"]["forward"][0]["witness"]["output"], dict(pc=1, out=0))
        self.assertIn("added", {q["kind"] for q in r["questions"]})
        self.assertIn("omitted", {q["kind"] for q in analyze(P, TEXT, b, a)["questions"]})

    def test_typed_opposite(self):
        a = bundle(rule(writes=dict(out=1)))
        r = analyze(P, TEXT, a, bundle(rule()))
        self.assertEqual(r["review"]["forward"][0]["witness"]["alternative"], 0)
        self.assertEqual(r["review"]["forward"][0]["violations"], 4)
        self.assertEqual(r["review"]["reverse_counts"], {"counterexample": 1})

    def test_correlated_error_is_a_blind_spot(self):
        a = bundle(rule(writes=dict(out=0, pc=0)))
        r = analyze(P, TEXT, a, a)
        # Both guesses overconstrain ordinary stalls. Equal IR is not proof of intent.
        self.assertEqual(r["verdict"], "no_issue_in_slice")

    def test_reorder_axes(self):
        a = bundle(rule(dict(s=0), dict(out=1)))
        b = dict(P, axes=dict(s=[0, 1], rst=[0, 1]))
        self.assertEqual(
            intervention(analyze(P, TEXT, a), analyze(b, TEXT, a))["changed_fields"], 0
        )

    def test_no_source_execution(self):
        with self.assertRaises(ValueError):
            numerals("by sorry")
        with self.assertRaises(ValueError):
            numerals(True)
        a = bundle(rule())
        a["notes"] = ["#eval malicious"]
        code, _ = emit({"#eval injected": analyze(P, TEXT, a)})
        self.assertNotIn("#eval", code)

    def test_incomplete_lean_output(self):
        for log in ("", "'SpecCheck.summary_iff' depends on axioms: [sorryAx]", "warning: sorry"):
            with self.assertRaises(ValueError):
                validate(log, {}, "")
