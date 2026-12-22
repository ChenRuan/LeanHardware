"""Portable prompt and observation adapters for a timing clarification round.

The caller owns simulation and model invocation. Only the editor sees the
new designer trace. The writer receives the reviewed text and original draft.
"""

import json
import re

from .spec_ir import check
from .temporal import review

_PLAN = """Act as an independent hardware requirements reviewer. No tools, files, internet, hidden tests, source retrieval or previous knowledge of particular benchmark solutions.
Design exactly SIX different short *input* histories for a designer who can report outputs after EACH cycle. Do not give expected results or HDL. Choose legal, meaningful operations using the original public protocol. We need to clarify ambiguous timing, especially which state is sampled and how long a result is retained.
1. A complete normal transaction from reset with distinctive nonzero data. Include idle tail long enough to see its output and clearing.
2. Two or three different transactions back to back, including through an output/rollover boundary.
3. Interrupt halfway (gap, enable or valid change, stall or wrong sequence); resume; then run a complete one.
4. Exercise exact threshold and one past, change mode or configuration around a sensitive edge. Drive boundary data.
5. Exercise a legal simultaneous event or priority conflict, then a quiet period, then an independent operation.
6. A different state/history hazard, preferably an in-flight reset and restart, or a longer mixed run.
Adapt to the specific design rather than forcing inapplicable scenarios. For multi-stage designs make sequences long enough to see results; for computations vary operands and signs. For a CPU use valid encoded instructions and realistic bus events. For dividers use repeats so that real events occur. For pattern matchers include matches and overlaps. Keep each history <=24 distinct steps and usually 8-25 cycles. Use n for long repeats.
Return a single valid JSON object with key "paths" containing exactly six arrays of steps, nothing else. Do not return explanations or markdown. Follow these pin rules literally:
"""
_EDIT = """You are a specification editor, not the RTL writer. You only have requirements,
previous confirmations and observed behavior of a designer model. Do not access
tools, files, external sources or prior tests. Identify the general rule that was
missing or incorrect, so a different engineer can implement this behavior without
seeing any waveform. Derive precise input conditions, sampling time, output timing,
state transitions, idle/overlap cases and reset interactions when evidenced.
Return only up to 1800 characters of concise plain English specification additions
or corrections. Make observations distinct from uncertain generalizations, and
explicitly override misleading parts of the original when contradicted. If a
point is unknown say what remains unconfirmed. No source code, test vectors,
history IDs, waveform tables, trace replies, testbench, oracle internals or
guess about grading. Do not overfit. Use constants only for a general rule.
Public specification:
"""
_REVISE = """Independently review and optionally correct the existing design based on its requirements. No tools, reference lookups, internet, testbench guesses or files. Retain all working behavior, widths and public interfaces. Follow the most recent confirmed designer rules where applicable. Use a general synthesizable solution. Do not hard-code examples. If current design is correct, output exactly KEEP. Otherwise output the entire SystemVerilog source for TopModule including required submodules, without markdown, explanations or test code.\n"""
_SIGNALS = """\nThe designer supplied these observed pin values. Each inputs list is a new experiment starting after reset; data pins assumed zero unless driven in THAT step. Cycle numbering from 1, n is run length. Sample suffix b=settled inputs before rising edge, r=settled just after rising edge, f=settled just after falling edge. Each signal list shows [time,value] for the FIRST sample and each CHANGE since the previous sample, holding the same value until next change on sampled cycles. Samples each cycle b,r,f (dual-clock: f only), unless the sampled_cycles subset is specified. Unsigned decimal bit patterns. null=unknown, not binding. 'draft' is the measured behavior if different. 'designer' is the intended behavior. These observations take priority over ambiguous descriptions above, within the observed part of the contract. Treat them as clues to a general state/output rule, not lookup entries.\n"""


def planning_prompt(brief, protocol):
    """No design, designer values, or grading information in this step."""
    return _PLAN + protocol + "\nOriginal public specification:\n" + brief


def _reduce(samples, pin):
    changes = []
    for frame in samples:
        v = frame["designer"][pin]
        if not changes or changes[-1][1] != v:
            changes.append([str(frame["cycle"]) + frame["phase"][0], v])
    return {"designer": changes}


def _stimulus(steps):
    check(type(steps) is list and 1 <= len(steps) <= 32, "bad stimulus")
    cycles = 0
    for i, step in enumerate(steps):
        check(type(step) is dict, "bad pin drive")
        for p, v in step.items():
            check(
                type(p) is str and re.fullmatch(r"[a-zA-Z_]\w{0,95}", p, re.ASCII), "bad pin name"
            )
            if p == "phase":
                check(i == len(steps) - 1 and v in ("before", "rise", "fall"), "bad final phase")
            elif p == "edge":
                check(
                    type(v) is str and re.fullmatch(r"[a-zA-Z_]\w{0,95}", v, re.ASCII),
                    "bad clock name",
                )
            else:
                check(type(v) is int and 0 <= v < 2**256, "bad input")
        n = step.get("n", 1)
        check(1 <= n <= 4096, "repeat out of range")
        cycles += n
    check(cycles <= 4096, "too many cycles")
    return cycles


def _histories(data, stimuli):
    # Lossless run-length encoding over complete sampled cycles. No implicit
    # interpolation of an unmeasured phase, or of a cycle between two samples.
    hs = data["histories"]
    check(type(stimuli) is dict and set(stimuli) == {h["id"] for h in hs}, "misaligned stimuli")
    traces = []
    for h in hs:
        steps = stimuli[h["id"]]
        n = _stimulus(steps)
        samples = h["samples"]
        cycles = {}
        for s in samples:
            cycles.setdefault(s["cycle"], []).append(s["phase"])
        check(max(cycles) == n, "terminal cycle does not match stimulus")
        phases = ["fall"] if h["endpoint"] == "fall" else ["before", "rise", "fall"]
        check(
            h["endpoint"] in ("rise", "fall") and all(x == phases for x in cycles.values()),
            "time review requires complete phases within sampled cycles",
        )
        item = {"inputs": steps}
        observations = {pin: _reduce(samples, pin) for pin in data["widths"]}
        item["observations"] = observations
        if len(cycles) != n:
            item["sampled_cycles"] = list(cycles)
        traces.append(item)
    return traces


def editor_prompt(brief, protocol, confirmed, data, stimuli):
    """None means no new disagreement, not full verification."""
    result, _, _ = review(data)
    traces = _histories(data, stimuli)
    if not result["questions"]:
        return None
    return (
        _EDIT
        + brief
        + "\n"
        + confirmed
        + "\n"
        + protocol
        + _SIGNALS
        + json.dumps(traces, separators=(",", ":"))
    )


def revision_prompt(brief, protocol, confirmed, draft, *, clarification=None):
    """Pass only independently reviewed prose, never the observation object."""
    suffix = ""
    if clarification is not None:
        check(
            type(clarification) is str and 0 < len(clarification.strip()) <= 2300,
            "clarification requires review: missing or over length",
        )
        check(
            not re.search(
                r"(?i)\b(endmodule|always_ff|initial begin)\b|\x60\x60\x60", clarification
            ),
            "clarification requires review: possible HDL",
        )
        suffix = (
            "\nAdditional temporal clarifications from a separate specification review:\n"
            + clarification.strip()
        )
    return _REVISE + brief + "\n" + protocol + confirmed + suffix + "\nDRAFT:\n" + draft
