"""Map a finite review back to a sealed, pre-decision LeanSpec step."""

import json
import re
import sys
from argparse import ArgumentParser
from pathlib import Path

if __package__ == "speccheck":  # after sourcing env.sh
    from common import provenance
else:
    from ..common import provenance

from .spec_ir import check, sha


def mapping(doc, extraction, probe, properties, packet=None):
    anchors = {}
    for entry in extraction["clauses"]:
        cid, text = entry["id"], entry["text"]
        start, end = entry["span"]
        check(isinstance(cid, str) and cid and cid not in anchors, "duplicate clause id")
        check(
            type(start) is type(end) is int
            and 0 <= start < end <= len(doc)
            and doc[start:end] == text,
            "clause not in supplied source: " + cid,
        )
        a, b = 1 + doc.count("\n", 0, start), 1 + doc.count("\n", 0, end - 1)
        anchors[cid] = dict(
            first=a,
            last=b,
            status=entry.get("status"),
            async_term=bool(re.search(r"\basynchronous\b", text, re.I)),
        )
    seen, by_clause, cues = set(), {cid: [] for cid in anchors}, []
    after = bool(probe.get("clock") and probe.get("sample") == "after_edge")
    for rule in properties["properties"]:
        name, basis = rule["name"], rule["basis"]
        check(isinstance(name, str) and name not in seen, "invalid property name")
        check(
            isinstance(basis, list)
            and all(isinstance(cid, str) and cid in anchors for cid in basis),
            "unknown source clause for " + name,
        )
        seen.add(name)
        for cid in basis:
            by_clause[cid].append(name)
        async_basis = [cid for cid in basis if anchors[cid]["async_term"]]
        if after and async_basis:
            cues.append(
                dict(
                    check="phase_review",
                    property=name,
                    statement=rule.get("statement"),
                    source_ids=async_basis,
                    lines=[[anchors[c]["first"], anchors[c]["last"]] for c in async_basis],
                    entailed=rule.get("entailed"),
                    vacuous=rule.get("vacuous"),
                    question="Can post-edge samples distinguish immediate response from waiting for a clock edge?",
                )
            )
    linked = []
    if packet is not None:
        check(
            packet.get("document_sha256", packet.get("sha256")) == sha(doc),
            "review belongs to a different document",
        )
        for i, q in enumerate(packet["questions"], 1):
            lines = set(q["proposal_lines"] + q["evidence_lines"])
            ids = [
                cid
                for cid, a in anchors.items()
                if any(a["first"] <= n <= a["last"] for n in lines)
            ]
            linked.append(
                dict(
                    question=i,
                    field=q["field"],
                    kind=q["kind"],
                    nearby_clause_ids=ids,
                    nearby_properties=sorted({prop for cid in ids for prop in by_clause[cid]}),
                )
            )
    return dict(
        source_sha256=sha(doc),
        clauses=len(anchors),
        properties=len(seen),
        sample=probe.get("sample"),
        clock=probe.get("clock"),
        phase_review=cues,
        line_links=linked,
        note="Line overlap aids navigation only. Timing cues are not proven errors.",
    )


def load_step(path):
    """Consume a single round-one envelope; never reopen a live case directory."""
    check(path.stat().st_size <= 32 * 1024 * 1024, "step envelope too large")
    step = json.loads(path.read_bytes())
    names = ["input", "extraction", "formalization", "diagnosis", "properties"]
    check(
        isinstance(step, dict) and type(step.get("step")) is int and step["step"] in (1, 2, 4),
        "expected step 01, 02 or 04",
    )
    run = step["run"]
    check(isinstance(run, str) and run, "missing run name")
    artifacts = {}
    for index in range(step["step"], -1, -1):
        check(
            isinstance(step, dict)
            and type(step.get("step")) is int
            and step.get("step") == index
            and step.get("name") == names[index]
            and step.get("run") == run
            and type(step.get("round")) is int
            and step.get("round") == 1
            and step.get("sealed") is True
            and step.get("ok") is True
            and isinstance(step.get("produced"), dict),
            f"invalid, failed or unsealed round-one step {index}",
        )
        artifacts[index] = step["produced"]
        step = step["inherited"]
    check(step is None, "unexpected predecessor of step 00")
    doc = artifacts[0]["prose"]
    check(
        isinstance(doc, str) and artifacts[0]["prose_sha256"] == provenance.sha256(doc),
        "Stage 1 source digest mismatch",
    )
    extraction = artifacts[1]["extraction"]
    if 4 in artifacts:
        properties = artifacts[4]["properties"]
    elif 2 in artifacts:
        # Stage 1 only sends expressible claims to propcheck. Do not consume
        # step 03/04 results (or any answers) in this pre-diagnosis scan.
        claims = extraction["properties"]
        check(
            all(isinstance(c, dict) and type(c.get("expressible")) is bool for c in claims),
            "missing property expressibility",
        )
        properties = {
            "properties": [
                {k: c[k] for k in ("name", "basis", "statement")}
                for c in claims
                if c["expressible"]
            ]
        }
    else:
        properties = {"properties": []}
    return doc, extraction, artifacts[2]["probe"] if 2 in artifacts else {}, properties


def read_step(path, doc):
    source, *artifacts = load_step(path)
    check(source == doc, "Stage 1 input differs from spec.txt")
    return artifacts


def scan(path):
    doc, extraction, probe, properties = load_step(path)
    check("sample" in probe, "pass step 02 or 04 for observation-phase review")
    return mapping(doc, extraction, probe, properties)


def main():
    ap = ArgumentParser(
        description="Inspect a sealed Stage 1 property snapshot without rerunning the pipeline."
    )
    ap.add_argument(
        "snapshot",
        type=Path,
        help="steps/round1/02_formalization.json (early) or 04_properties.json (audit)",
    )
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--strict", action="store_true", help="return 2 when timing needs review")
    a = ap.parse_args()
    try:
        result = scan(a.snapshot)
        with a.out.open("x", encoding="utf-8") as fp:
            json.dump(result, fp, ensure_ascii=False, indent=2)
            fp.write("\n")
    except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
        print("UNRESOLVED:", str(exc)[:300], file=sys.stderr)
        return 1
    print(
        f"{result['properties']} properties, {len(result['phase_review'])} observation-phase cues"
    )
    return 2 if a.strict and result["phase_review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
