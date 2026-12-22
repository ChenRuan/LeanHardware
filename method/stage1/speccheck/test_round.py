"""Offline regressions for the CLI output and source links."""

import json
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path

from .check import edit_flags, prepare, run, store
from .spec_ir import sha
from .stage1 import mapping, read_step, scan

EXAMPLE = Path(__file__).resolve().parent / "example"


def envelope(doc):
    clause = doc.splitlines()[0]
    stages = [
        ("input", dict(prose=doc, prose_sha256=sha(doc)[:12])),
        (
            "extraction",
            dict(
                extraction={
                    "clauses": [{"id": "c1", "span": [0, len(clause)], "text": clause}],
                    "properties": [
                        {
                            "name": "instant",
                            "statement": clause,
                            "basis": ["c1"],
                            "expressible": True,
                        },
                        {
                            "name": "manual",
                            "statement": clause,
                            "basis": ["c1"],
                            "expressible": False,
                        },
                    ],
                }
            ),
        ),
        ("formalization", dict(probe={"clock": "clk", "sample": "after_edge"})),
        ("diagnosis", {}),
        ("properties", dict(properties={"properties": [{"name": "instant", "basis": ["c1"]}]})),
    ]
    node = None
    for i, (name, produced) in enumerate(stages):
        node = dict(
            name=name,
            step=i,
            round=1,
            run="sample",
            sealed=True,
            ok=True,
            produced=produced,
            inherited=node,
        )
    return node


class RoundTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.path = self.d / "snapshot.json"
        self.doc = "Reset is asynchronous.\n"
        self.data = envelope(self.doc)

    def test_before_and_after_checking_properties(self):
        for depth in [1, 2, 4]:
            node = self.data
            for _ in range(4 - depth):
                node = node["inherited"]
            store(self.path, node)
            packet = dict(
                sha256=sha(self.doc),
                questions=[dict(field="q", kind="open", proposal_lines=[1], evidence_lines=[])],
            )
            result = mapping(self.doc, *read_step(self.path, self.doc), packet=packet)
            self.assertEqual(result["line_links"][0]["nearby_clause_ids"], ["c1"])
            self.assertEqual(len(result["phase_review"]), int(depth >= 2))
            self.assertEqual(
                result["line_links"][0]["nearby_properties"], ["instant"] if depth >= 2 else []
            )

    def test_scan_uses_only_pre_diagnosis_claims(self):
        early = self.data["inherited"]["inherited"]
        store(self.path, early)
        result = scan(self.path)
        self.assertEqual(result["properties"], 1)
        self.assertIsNone(result["phase_review"][0]["entailed"])
        self.assertEqual(result["phase_review"][0]["lines"], [[1, 1]])
        for probe in [
            {"clock": None, "sample": "after_edge"},
            {"clock": "clk", "sample": "before_edge"},
        ]:
            early["produced"]["probe"] = probe
            store(self.path, early)
            self.assertEqual(scan(self.path)["phase_review"], [])

    def test_sync_clause_alone_is_not_a_timing_warning(self):
        store(self.path, envelope("Reset is synchronous.")["inherited"]["inherited"])
        self.assertEqual(scan(self.path)["phase_review"], [])

    def test_reject_mismatched_chains(self):
        for attr, value in [
            ("step", 3),
            ("sealed", False),
            ("ok", False),
            ("round", 2),
            ("run", "different"),
        ]:
            with self.subTest(attr=attr), self.assertRaises(ValueError):
                bad = deepcopy(self.data)
                bad["inherited"]["inherited"][attr] = value
                store(self.path, bad)
                read_step(self.path, self.doc)
        store(self.path, self.data)
        with self.assertRaises(ValueError):
            read_step(self.path, self.doc + "more")
        self.data["step"] = 6
        store(self.path, self.data)
        with self.assertRaises(ValueError):
            read_step(self.path, self.doc)

    def test_bad_source_and_basis(self):
        ext = self.data["inherited"]["inherited"]["inherited"]["produced"]["extraction"]
        with self.assertRaises(ValueError):
            mapping(self.doc, ext, {}, dict(properties=[dict(name="p", basis=["bad"])]))
        with self.assertRaises(ValueError):
            mapping(self.doc, ext, {}, dict(properties=[]), packet=dict(sha256=sha("other")))
        with self.assertRaises(ValueError):
            mapping(" " + self.doc, ext, {}, dict(properties=[]))

    def test_example_strict_and_prompts(self):
        doc, _ = prepare(EXAMPLE)
        store(self.path, envelope(doc))
        prior = self.path.read_bytes()
        with redirect_stdout(StringIO()):
            self.assertEqual(run(EXAMPLE, self.d / "prompts", prompts=True), 0)
            self.assertNotEqual(
                (self.d / "prompts/author.txt").read_bytes(),
                (self.d / "prompts/reader.txt").read_bytes(),
            )
            out = self.d / "review"
            self.assertEqual(
                run(EXAMPLE, out, variants=["change"], strict=True, stage1=self.path), 2
            )
            self.assertEqual(self.path.read_bytes(), prior)
            self.assertTrue((out / "links.json").exists())
            packet = json.loads((out / "questions.json").read_bytes())
            self.assertEqual(packet["edit_signals"], {"change": ["intervention_inert"]})
            self.assertEqual(
                [(q["kind"], q["input"]) for q in packet["questions"]],
                [("added", {"enabled": 1, "request": 0})],
            )
            with self.assertRaises(ValueError):
                run(EXAMPLE, out)
            clean = self.d / "clean"
            clean.mkdir()
            for name in ["spec.txt", "profile.json", "author.json"]:
                (clean / name).write_bytes((EXAMPLE / name).read_bytes())
            with self.assertRaises(ValueError):
                run(clean, self.d / "nocheck")
            (clean / "reader.json").write_bytes((EXAMPLE / "author.json").read_bytes())
            self.assertEqual(run(clean, self.d / "same", strict=True), 0)

    def test_edit_scope(self):
        _, profile = prepare(EXAMPLE)
        info = dict(changes=[dict(x={"request": 0}, field="grant", before=[], after=[1])])
        self.assertEqual(edit_flags("remove", info, profile), ["deletion_added_behavior"])
        self.assertEqual(edit_flags("restyle", info, profile), ["paraphrase_drift"])
        scope = dict(field="grant", when={"request": 1})
        self.assertIn("outside_declared_scope", edit_flags("change", info, profile, scope))
        with self.assertRaises(ValueError):
            edit_flags("change", info, profile, dict(field="x", when={}))
