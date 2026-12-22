"""SpecCheck: offline, no model client and no access to reference RTL."""

import json
from argparse import ArgumentParser
from pathlib import Path
from subprocess import TimeoutExpired

from .engine import analyze, intervention
from .prompting import make_prompt
from .proof import emit, execute
from .spec_ir import check, decode, domain, sha
from .stage1 import mapping, read_step


def store(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(value, str):
        value = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    path.write_bytes(value.encode("utf-8"))


def read_file(p, limit=200_000):
    check(p.stat().st_size <= limit, f"file too large: {p.name}")
    return p.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")


def prepare(source):
    text = read_file(source / "spec.txt", 100_000)
    profile = decode(read_file(source / "profile.json", 20_000))
    check(
        set(profile) == {"axes", "bits", "frame"}
        and type(profile["frame"]) is str
        and profile["frame"].strip()
        and text.strip(),
        "provide nonempty spec and axes, bits, frame",
    )
    domain(profile)
    return text, profile


def audit(source, require_evidence=True):
    doc, p = prepare(source)
    reply = decode(read_file(source / "author.json"))
    evidence = source / "reader.json"
    check(evidence.is_file() or not require_evidence, "missing independent reader.json")
    reader = decode(read_file(evidence)) if evidence.is_file() else None
    return analyze(p, doc, reply, reader)


def edit_flags(k, delta, p, scope=None):
    """Review signals, not pass/fail labels for the model. The allowed footprint
    is supplied separately and is never included in an extraction prompt."""
    signals = []
    rows = delta["changes"]
    if k == "restyle" and rows:
        signals.append("paraphrase_drift")
    if k == "change" and not rows:
        signals.append("intervention_inert")
    if k == "remove" and any(len(c["before"]) <= 1 and c["after"] for c in rows):
        signals.append("deletion_added_behavior")
    if any(len(c["after"]) > 1 and len(c["before"]) <= 1 for c in rows):
        signals.append("new_conflict")
    if scope is not None:
        check(
            type(scope) is dict
            and set(scope) == {"field", "when"}
            and scope["field"] in p["bits"]
            and type(scope["when"]) is dict
            and all(
                axis in p["axes"] and type(v) is int and v in p["axes"][axis]
                for axis, v in scope["when"].items()
            ),
            "bad edit scope",
        )
        if any(
            c["field"] != scope["field"] or any(c["x"][a] != v for a, v in scope["when"].items())
            for c in rows
        ):
            signals.append("outside_declared_scope")
    return signals


def run(source, out, *, prompts=False, variants=(), lean=False, strict=False, stage1=None):
    check(not out.exists() or not any(out.iterdir()), "choose an empty output directory")
    doc, p = prepare(source)
    upstream = read_step(stage1, doc) if stage1 else None
    if prompts:
        for role in ("author", "reader"):
            store(out / (role + ".txt"), make_prompt(doc, p, role))
        print("Two isolated prompts written. Model invocation is external.")
        return 0
    result = audit(source)
    reports = {"original": result}
    changes = {}
    for k in variants:
        check(
            k in ("restyle", "remove", "change") and k not in changes,
            "edit name must be restyle, remove or change",
        )
        edited = audit(source / k, require_evidence=False)
        check(
            result["document_sha256"] != edited["document_sha256"], "edit left document unchanged"
        )
        reports[k] = edited
        changes[k] = intervention(result, edited)
        sidecar = source / k / "scope.json"
        scope = decode(read_file(sidecar)) if sidecar.is_file() else None
        changes[k]["scope"] = scope
        changes[k]["signals"] = edit_flags(k, changes[k], p, scope)
    code, idx = emit(reports)
    store(out / "Audit.lean", code)
    store(out / "index.json", idx)
    require_review = result["verdict"] != "no_issue_in_slice" or any(
        v["signals"] for v in changes.values()
    )
    packet = dict(
        sha256=sha(doc),
        profile=p,
        questions=result["questions"],
        unconfirmed=[],
        review=bool(require_review),
        edit_signals={k: v["signals"] for k, v in changes.items()},
        edits={k: v["changed_fields"] for k, v in changes.items()},
    )
    for r in result["review"]["forward"]:
        if r["state"] != "supported":
            packet["unconfirmed"].append(r)
    if upstream:
        links = mapping(doc, *upstream, packet=packet)
        store(out / "links.json", links)
        packet["phase_review"] = links["phase_review"]
        require_review = require_review or bool(links["phase_review"])
        packet["review"] = require_review
        print("Stage 1 clauses:", links["clauses"], "timing cues:", len(links["phase_review"]))
    store(out / "questions.json", packet)
    store(out / "report.json", dict(reports=reports, edits=changes))
    if lean:
        receipt, log = execute(code, idx)
        store(out / "lean.log", log)
        store(out / "receipt.json", receipt)
    print("proposed:", result["proposal"]["counts"], "independent:", result["evidence"]["counts"])
    print(
        "rule review:", result["review"]["forward_counts"], "questions:", len(result["questions"])
    )
    print("edit deltas:", packet["edits"], "Lean:", "checked" if lean else "not run")
    if any(packet["edit_signals"].values()):
        print("edit signals:", packet["edit_signals"])
    print("REVIEW" if require_review else "NO_ISSUE_IN_SLICE")
    return 2 if strict and require_review else 0


def main():
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path, help="spec.txt + profile.json + author.json + reader.json")
    ap.add_argument("--out", type=Path, required=True, help="a new or empty output directory")
    ap.add_argument(
        "--prompts",
        action="store_true",
        help="prepare inputs for two independent reads; no replies needed",
    )
    ap.add_argument(
        "--edit",
        action="append",
        choices=["restyle", "remove", "change"],
        default=[],
        help="read spec.txt, profile.json, author.json in this subfolder (repeatable)",
    )
    ap.add_argument(
        "--lean", action="store_true", help="check all closed theorems using lean on PATH"
    )
    ap.add_argument("--strict", action="store_true", help="return exit status 2 on a review signal")
    ap.add_argument(
        "--stage1",
        type=Path,
        help="optional sealed round-one step 01, 02 or 04 JSON",
    )
    args = ap.parse_args()
    if args.prompts and (args.edit or args.lean or args.strict or args.stage1):
        ap.error("--prompts does not audit")
    try:
        return run(
            args.input,
            args.out,
            prompts=args.prompts,
            variants=args.edit,
            lean=args.lean,
            strict=args.strict,
            stage1=args.stage1,
        )
    except (ValueError, OSError, KeyError, TypeError, RecursionError, TimeoutExpired) as e:
        print("UNRESOLVED:", str(e)[:300])
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
