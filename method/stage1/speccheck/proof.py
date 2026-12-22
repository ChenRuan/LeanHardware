"""Emit closed Lean statements from validated unsigned data, never from natural-language strings."""

import re
import subprocess
import time
from pathlib import Path

from .spec_ir import check, domain, sha

ROOT = Path(__file__).resolve().parent
BASE = [
    "SpecCheck.summary_iff",
    "SpecCheck.no_solution",
    "SpecCheck.singleton",
    "SpecCheck.two_choices",
]


def numerals(x):
    if type(x) is int and 0 <= x < 2**64 + 2:
        return str(x)
    if type(x) is list:
        return "[" + ",".join(map(numerals, x)) + "]"
    if type(x) is tuple and len(x) == 2:
        return "(" + ",".join(map(numerals, x)) + ")"
    raise ValueError("data must be unsigned integers, pairs or lists")


def lower(profile, rule):
    a, b = list(profile["axes"]), list(profile["bits"])
    return (
        [(a.index(k), v) for k, v in rule["when"].items()],
        [(b.index(k), v) for k, v in rule["set"].items()],
    )


def emit(entries):
    """Each report name is kept outside the Lean program in a separate index."""
    code = [(ROOT / "Kernel.lean").read_text(encoding="utf-8"), "open SpecCheck"]
    index = {}

    def theorem(label, statement, info):
        code.extend(
            [f"theorem {label} : {statement} := by decide +kernel", "#print axioms " + label]
        )
        index[label] = info

    signatures = {}
    for name, report in entries.items():
        profile = report["profile"]
        fields = list(profile["bits"])
        axes = list(profile["axes"])
        xs = domain(profile)
        a = numerals(list(profile["axes"].values()))
        widths = numerals(list(profile["bits"].values()))
        names = {}
        for side in ("proposal", "evidence"):
            part = report.get(side)
            if part is None:
                continue
            rules = [lower(profile, r) for r in part["rules"]]
            grid = []
            for row in part["table"]:
                v = [row["outputs"][k] for k in fields]
                grid.append(
                    [
                        0
                        if z["kind"] == "open"
                        else 1
                        if z["kind"] == "conflict"
                        else z["values"][0] + 2
                        for z in v
                    ]
                )
            check(xs == [t["x"] for t in part["table"]], "wrong projection or row order")
            key = (a, widths, numerals(rules), numerals(grid))
            item = dict(case=name, side=side)
            if key in signatures:
                names[side], label = signatures[key]
                index[label]["tables"].append(item)
                continue
            i = len(signatures)
            var = f"rules{i}"
            label = f"grid{i}"
            code.append(f"def {var} : List Rule := {key[2]}")
            theorem(
                label,
                f"grid {a} {var} {len(fields)} = {key[3]}",
                dict(tables=[item], rows=len(xs), fields=len(fields)),
            )
            names[side] = var
            signatures[key] = var, label
        for direction, side, other in [
            ("forward", "proposal", "evidence"),
            ("reverse", "evidence", "proposal"),
        ]:
            if report["review"] is None:
                continue
            for j, item in enumerate(report["review"][direction]):
                w = item["witness"]
                if w is None:
                    continue
                tested = dict(report[side]["rules"][item["rule"] - 1])
                tested["set"] = {item["field"]: item["value"]}
                prop = numerals(lower(profile, tested))
                x = numerals([w["x"][k] for k in axes])
                ys = numerals([w["output"][k] for k in fields])
                stmt = f"refutes {a} {widths} {names[other]} {prop} {x} {ys} = true"
                theorem(
                    "witness" + str(len(index)),
                    stmt,
                    dict(
                        case=name,
                        direction=direction,
                        check=j,
                        field=item["field"],
                        rule=item["rule"],
                        model=w,
                    ),
                )
    return "\n".join(code) + "\n", index


def validate(log, index, code):
    lines = []
    for line in log.splitlines():
        if not line.strip():
            continue
        m = re.fullmatch(
            r"'([^']+)' (?:does not depend on any axioms|depends on axioms: \[(.*)\])", line
        )
        check(
            m
            and (
                not m[2] or set(m[2].split(", ")) <= {"propext", "Classical.choice", "Quot.sound"}
            ),
            "unexpected Lean diagnostic: " + line[:200],
        )
        lines.append(m[1])
    check(lines == BASE + list(index), "proof list is incomplete")
    return dict(
        lean_program_sha256=sha(code),
        log_sha256=sha(log),
        generic_lemmas=len(BASE),
        grid_theorems=sum("tables" in x for x in index.values()),
        table_instances=sum(len(x.get("tables", [])) for x in index.values()),
        counterexample_theorems=sum("model" in x for x in index.values()),
    )


def execute(code, index, runner=None):
    import tempfile

    start = time.monotonic()
    if runner is not None:
        version, log = runner(code)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Audit.lean").write_bytes(code.encode())

            def lean(args):
                x = subprocess.run(["lean", *args], cwd=tmp, capture_output=True, timeout=180)
                check(x.returncode == 0, (x.stderr + x.stdout).decode("utf8", "replace")[-600:])
                return x.stdout.decode().replace("\r\n", "\n")

            version = lean(["--version"]).strip()
            log = lean(["-j1", "Audit.lean"])
    return dict(
        **validate(log, index, code), version=version, seconds=round(time.monotonic() - start, 3)
    ), log
