"""Optional review of approved, source-linked expectations before accepting testimony.

Expected outputs are independent requirements, not values inferred from the
designer trace. Binding the source and stimulus does not prove the extraction.
"""

import json
from pathlib import Path

from . import temporal, timing_flow
from .spec_ir import check, sha


def binding(brief, protocol, stimuli):
    """Pin the source, clock protocol and drives before observing any circuit."""
    check(
        type(brief) is type(protocol) is str and brief.strip() and protocol.strip(),
        "empty input",
    )
    check(type(stimuli) is dict, "expected histories")
    encoded = json.dumps(
        [protocol, stimuli], sort_keys=True, allow_nan=False, separators=(",", ":")
    )
    return {"brief_sha256": sha(brief), "experiment_sha256": sha(encoded)}


def _compare(brief, data, rules):
    lines = brief.splitlines()
    index = {
        (h["id"], s["cycle"], s["phase"]): s
        for h in data["histories"]
        for s in h["samples"]
    }
    widths = data["widths"]
    check(type(rules) is list and 0 < len(rules) <= 4096, "expect 1..4096 obligations")
    seen = set()
    points, conflicts, missing, rejected = {}, [], [], []
    for r in rules:
        check(
            type(r) is dict
            and set(r) == {"lines", "history", "cycle", "phase", "pin", "value"},
            "invalid obligation",
        )
        cites = r["lines"]
        check(
            type(cites) is list
            and 0 < len(cites) <= 64
            and all(
                type(n) is int and 0 < n <= len(lines) and lines[n - 1].strip()
                for n in cites
            ),
            "invalid citation",
        )
        at = (r["history"], r["cycle"], r["phase"])
        check(
            type(at[0]) is type(at[2]) is str and type(at[1]) is int and at in index,
            "obligation outside sampled history",
        )
        pin, expected = r["pin"], r["value"]
        check(type(pin) is str and pin in widths, "unknown pin")
        check(
            type(expected) is int and 0 <= expected < 2 ** widths[pin],
            "invalid required value",
        )
        check(
            (*at, pin) not in seen,
            "duplicate obligation; resolve conflicts before review",
        )
        seen.add((*at, pin))
        frame = index[at]
        answer = frame["designer"][pin]
        revision = frame["revision"][pin] if "revision" in frame else None
        points.setdefault((expected, answer, revision), None)
        if answer is None:
            missing.append(r)
        elif answer != expected:
            conflicts.append(dict(r, observed=answer))
        if "revision" in frame and revision != expected:
            rejected.append(dict(r, observed=revision))
    return list(points), conflicts, missing, rejected


def _proof(proof, guards, clear, keep):
    body = Path(__file__).with_name("Protected.lean").read_text(encoding="utf-8")
    chunks = []
    for off in range(0, len(guards), 64):
        values = ",\n".join(map(temporal._lean_point, guards[off : off + 64]))
        chunks.append(f"def rule{off} : List Point := [\n{values}\n]")
    pieces = " ++ ".join(f"rule{i}" for i in range(0, len(guards), 64))
    return "\n".join(
        [
            proof,
            body.removeprefix("import Std\n"),
            "open SpecCheck.Protected",
            *chunks,
            f"def protectedPoints : List Point := {pieces}",
            f"theorem answers_ok : consistent protectedPoints = {str(clear).lower()} := by decide +kernel",
            f"theorem adoption_ok : adopt (improve observed) protectedPoints = {str(keep).lower()} := by decide +kernel",
            "#print axioms SpecCheck.Protected.adopt_iff",
            "#print axioms answers_ok",
            "#print axioms adoption_ok",
            "",
        ]
    )


def assess(brief, protocol, data, stimuli, plan):
    """Return a decision and Lean source to check separately. Does not run Lean."""
    seal = binding(brief, protocol, stimuli)
    check(type(plan) is dict and set(plan) == {*seal, "rules"}, "invalid review plan")
    check(all(plan[k] == v for k, v in seal.items()), "changed source or experiment")
    report, points, witnesses = temporal.review(data)
    timing_flow._histories(data, stimuli)
    guards, conflicts, missing, rejected = _compare(brief, data, plan["rules"])
    clear = not conflicts and not missing
    keep = clear and not rejected and report["improves_observations"]
    source = _proof(
        temporal.certificate(report, points, witnesses), guards, clear, keep
    )
    return dict(
        **seal,
        plan_sha256=sha(json.dumps(plan, sort_keys=True, separators=(",", ":"))),
        data_sha256=sha(json.dumps(data, sort_keys=True, separators=(",", ":"))),
        temporal=report,
        conflicts=conflicts,
        unanswered=missing,
        revision_violations=rejected,
        designer_consistent=clear,
        allow_revision=keep,
        certificate_sha256=sha(source),
    ), source


def guarded_editor_prompt(brief, protocol, confirmed, data, stimuli, plan):
    """Block the automatic handoff on a conflict, even if draft and designer agree."""
    result, _ = assess(brief, protocol, data, stimuli, plan)
    if not result["designer_consistent"]:
        return result, None
    return result, timing_flow.editor_prompt(brief, protocol, confirmed, data, stimuli)
