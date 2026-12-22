"""Reopen a timing requirement when independent observations disagree.

Run after a draft exists. Histories are a separate, typed observation channel,
not a replacement for LeanSpec's original witness menus or designer answers.
"""

import argparse
import json
import re
from pathlib import Path

from .spec_ir import _unique, check, sha

PHASES = ("before", "rise", "fall")
MAX_POINTS = 32768


def _name(x):
    return type(x) is str and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,95}", x, re.ASCII)


def _rows(data):
    check(
        type(data) is dict and set(data) == {"widths", "histories"}, "expected widths and histories"
    )
    widths, histories = data["widths"], data["histories"]
    check(type(widths) is dict and 0 < len(widths) <= 128, "invalid widths")
    for pin, width in widths.items():
        check(_name(pin) and type(width) is int and 1 <= width <= 256, "invalid port")
    check(type(histories) is list and histories, "no histories")
    seen = set()
    count = 0
    proposed = None
    for item in histories:
        check(type(item) is dict and set(item) == {"id", "endpoint", "samples"}, "invalid history")
        name, end, samples = item["id"], item["endpoint"], item["samples"]
        check(_name(name) and name not in seen, "bad or duplicate history ID")
        seen.add(name)
        check(end in PHASES and type(samples) is list and samples, "bad endpoint or samples")
        count += len(widths) * len(samples)
        check(count <= MAX_POINTS, "too many observations, split the review")
        prev = (0, 0)
        last = None
        for s in samples:
            check(type(s) is dict, "sample must be an object")
            roles = ["designer", "draft"]
            has = "revision" in s
            if proposed is None:
                proposed = has
            check(has == proposed, "incomplete revision")
            if has:
                roles.append("revision")
            check(set(s) == {"cycle", "phase", *roles}, "invalid sample keys")
            t, ph = s["cycle"], s["phase"]
            check(type(t) is int and 0 < t <= 2**32 and ph in PHASES, "invalid cycle or phase")
            at = (t, PHASES.index(ph))
            check(at > prev, "samples must be unique and chronological")
            prev = at
            if ph == end:
                last = s
            for role in roles:
                check(
                    type(s[role]) is dict and s[role].keys() == widths.keys(),
                    "missing or extra output",
                )
                for p, v in s[role].items():
                    check(
                        v is None or type(v) is int and 0 <= v < 2 ** widths[p],
                        "out-of-range output",
                    )
        check(last is not None and last["cycle"] == prev[0], "final cycle missing endpoint")
        for p in sorted(widths):
            yield name, p, samples, last, proposed


def _point(frame, pin):
    return (frame["designer"][pin], frame["draft"][pin], frame.get("revision", frame["draft"])[pin])


def _at(frame):
    return frame["cycle"], PHASES.index(frame["phase"])


def review(data):
    """First conflict per pin/history; compare every known sample, not just the first."""
    questions = []
    points = {}
    evidence = {}
    known = unknown = lost = repaired = wrong = 0
    proposed = False
    for name, pin, samples, last, has_revision in _rows(data):
        proposed = has_revision
        first = None
        hidden = None
        terminal = _point(last, pin)
        for s in samples:
            point = _point(s, pin)
            points.setdefault(point, None)
            required, before, after = point
            if required is None:
                unknown += 1
                continue
            known += 1
            if before == required:
                lost += int(after != required)
                continue
            wrong += 1
            repaired += int(after == required)
            if first is None:
                first = s
            if (
                hidden is None
                and before is not None
                and _at(s) < _at(last)
                and terminal[0] is not None
                and terminal[0] == terminal[1]
            ):
                hidden = s
                evidence.setdefault((point, terminal), None)
        if first is not None:
            q = dict(
                history=name,
                output=pin,
                cycle=first["cycle"],
                phase=first["phase"],
                draft=first["draft"][pin],
                designer=first["designer"][pin],
                endpoint_cycle=last["cycle"],
                endpoint_phase=last["phase"],
                endpoint_draft=terminal[1],
                endpoint_designer=terminal[0],
                hidden_at_endpoint=hidden is not None,
            )
            if hidden is not None:
                q.update(hidden_cycle=hidden["cycle"], hidden_phase=hidden["phase"])
            questions.append(q)
    out = dict(
        known=known,
        unknown=unknown,
        wrong_before=wrong,
        revision=proposed,
        repaired=repaired,
        lost=lost,
        wrong_after=wrong - repaired + lost,
        improves_observations=bool(proposed and repaired > 0 and not lost),
        questions=questions,
    )
    return out, list(points), list(evidence)


def _lean_point(point):
    def literal(v):
        return "none" if v is None else "some " + str(v)

    return "(" + ", ".join(map(literal, point)) + ")"


def certificate(result, points, evidence):
    """Check the finite decision over distinct value triples. No input text is Lean code."""
    header = Path(__file__).with_name("Temporal.lean").read_text(encoding="utf-8")
    lines = [
        header,
        "open SpecCheck.Temporal",
        "set_option maxRecDepth 8192",
        "set_option maxHeartbeats 8000000",
    ]
    # Deduplication preserves universal and existential claims. Retain multiplicity
    # and the mapping back to sample times in the original JSON, not in the proof.
    check(len(points) <= 4096 and len(evidence) <= 1024, "split certificate by history")
    for i in range(0, len(points), 64):
        values = ",\n".join(map(_lean_point, points[i : i + 64]))
        lines.append(f"def chunk{i} : List Point := [\n{values}\n]")
    terms = " ++ ".join(f"chunk{i}" for i in range(0, len(points), 64))
    flag = str(result["improves_observations"]).lower()
    lines += [
        f"def observed : List Point := {terms}",
        f"theorem observed_result : improve observed = {flag} := by decide +kernel",
    ]
    for i, (a, b) in enumerate(evidence):
        lines.append(
            f"theorem hidden_{i} : hidden {_lean_point(a)} {_lean_point(b)} = true := by decide +kernel"
        )
    lines += [
        "#print axioms improves_iff",
        "#print axioms hidden_iff",
        "#print axioms unknown_never_counts",
        "#print axioms observed_result",
    ]
    return "\n".join(lines) + "\n"


def write_review(raw, out):
    check(len(raw) <= 8_000_000, "input too large")
    data = json.loads(raw, object_pairs_hook=_unique)
    report, points, evidence = review(data)
    code = certificate(report, points, evidence)
    report.update(input_sha256=sha(raw), certificate_sha256=sha(code))
    out.mkdir(parents=True, exist_ok=False)
    (out / "Review.lean").write_text(code, encoding="utf-8", newline="\n")
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("observations", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    try:
        with args.observations.open("rb") as src:
            result = write_review(src.read(8_000_001), args.out)
    except (OSError, ValueError, RecursionError) as exc:
        ap.error(str(exc))
    print("Questions:", len(result["questions"]))
    print("Known observations:", result["known"], " unknown:", result["unknown"])
    if result["revision"]:
        print("Strict improvement on observations:", result["improves_observations"])
    print("Lean input emitted, not executed:", args.out / "Review.lean")


if __name__ == "__main__":
    main()
