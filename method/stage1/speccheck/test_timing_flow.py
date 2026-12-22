import json
import unittest

from .timing_flow import editor_prompt, planning_prompt, revision_prompt


class TimingFlowTest(unittest.TestCase):
    def setUp(self):
        self.frames = []
        for t in (1, 3, 4):
            for ph in ("before", "rise", "fall"):
                self.frames.append(
                    dict(
                        cycle=t,
                        phase=ph,
                        designer={"out": 1 if t == 3 else 0},
                        draft={"out": 37},
                        revision={"out": 38},
                    )
                )
        self.inputs = {"hist": [{"start": 1}, {"n": 3}]}
        self.data = dict(
            widths={"out": 8}, histories=[dict(id="hist", endpoint="rise", samples=self.frames)]
        )

    def edit(self):
        return editor_prompt("brief", "protocol", "confirmed", self.data, self.inputs)

    def test_separation(self):
        plan = planning_prompt("brief", "protocol")
        self.assertNotIn("confirmed", plan)
        text = self.edit()
        self.assertNotIn("37", text)
        self.assertNotIn("38", text)
        encoded = json.loads(text.splitlines()[-1])
        self.assertEqual(
            encoded,
            [
                {
                    "inputs": self.inputs["hist"],
                    "observations": {"out": {"designer": [["1b", 0], ["3b", 1], ["4b", 0]]}},
                    "sampled_cycles": [1, 3, 4],
                }
            ],
        )
        self.assertLess(text.index('"observations"'), text.index('"sampled_cycles"'))
        prompt = revision_prompt(
            "brief", "protocol", "confirmed", "RTL draft", clarification="corrected rule"
        )
        self.assertIn("corrected rule", prompt)
        self.assertTrue(prompt.endswith("RTL draft"))
        self.assertNotIn("sampled_cycles", prompt)
        self.assertNotIn("observations", prompt)

    def test_steady_and_unknown(self):
        for f in self.frames:
            f["draft"] = dict(f["designer"])
        self.assertIsNone(self.edit())
        for f in self.frames:
            f["designer"]["out"] = None
        self.assertIsNone(self.edit())

    def test_unknown_change_preserved(self):
        self.frames[1]["designer"]["out"] = None
        self.assertIn('["1r",null],["1f",0]', self.edit())

    def test_rejects_invalid_context(self):
        for stimuli in (
            [],
            [{"n": 5}],
            [{"n": 0}],
            [{"start": "text"}],
            [{"start": -1}],
            [{"n": True}],
        ):
            self.inputs["hist"] = stimuli
            with self.assertRaises(ValueError):
                self.edit()
        self.inputs = {"other": [{"n": 4}]}
        with self.assertRaises(ValueError):
            self.edit()
        self.inputs = {"hist": [{"n": 4}]}
        self.frames.pop(1)
        with self.assertRaises(ValueError):
            self.edit()

    def test_fall_only(self):
        self.data["histories"][0].update(endpoint="fall", samples=self.frames[2::3])
        self.assertIn('["1f",0]', self.edit())

    def test_review_instead_of_truncation(self):
        for clause in (" ", 123, "endmodule", "x" * 2301):
            with self.assertRaises(ValueError):
                revision_prompt("brief", "protocol", "confirmed", "RTL draft", clarification=clause)
