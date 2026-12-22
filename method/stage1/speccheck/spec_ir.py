"""Finite field obligations. Agent replies are parsed strictly as data."""

import hashlib
import json
import re
from collections import Counter
from itertools import product
from math import prod


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(x):
    return hashlib.sha256(x if isinstance(x, bytes) else x.encode()).hexdigest()


def _unique(pairs):
    obj = {}
    for k, x in pairs:
        check(k not in obj, "duplicate JSON key: " + k)
        obj[k] = x
    return obj


def decode(raw):
    check(len(raw) <= 200_000, "input too large")
    return json.loads(raw, object_pairs_hook=_unique)


def domain(p):
    axes, bits = p["axes"], p["bits"]
    check(
        type(axes) is type(bits) is dict and 1 <= len(bits) <= 12 and 1 <= len(axes) <= 12,
        "axis/field limits",
    )
    check(not set(axes).intersection(bits), "input and output names overlap")
    for k in [*axes, *bits]:
        check(re.fullmatch(r"[A-Za-z_]\w{0,63}", k, re.ASCII), "bad identifier")
    for vs in axes.values():
        check(
            type(vs) is list
            and 1 <= len(vs) <= 128
            and all(type(i) is int and 0 <= i < 2**64 for i in vs)
            and len(set(vs)) == len(vs),
            "bad axis",
        )
    check(prod(map(len, axes.values())) <= 512, "split profile: maximum 512 inputs")
    check(all(type(w) is int and 1 <= w <= 64 for w in bits.values()), "width must be 1..64")
    return [dict(zip(axes, x, strict=True)) for x in product(*axes.values())]


def parse(p, source, obj):
    domain(p)
    check(isinstance(source, str) and len(source) <= 100000, "bad document")
    lines = source.splitlines()
    check(
        type(obj) is dict
        and set(obj) == {"rules", "notes"}
        and type(obj["rules"]) is list
        and type(obj["notes"]) is list
        and all(type(s) is str for s in obj["notes"]),
        "bundle shape",
    )
    check(len(obj["rules"]) <= 256, "too many rules")
    normalized = []
    for i, r in enumerate(obj["rules"], 1):
        check(type(r) is dict and set(r) == {"when", "set", "lines"}, f"shape R{i}")
        when, writes, refs = r["when"], r["set"], r["lines"]
        check(type(when) is type(writes) is dict and writes, f"empty write R{i}")
        check(
            type(refs) is list
            and refs
            and all(type(n) is int and 0 < n <= len(lines) and lines[n - 1].strip() for n in refs),
            f"source line R{i}",
        )
        guard = {}
        for k, x in when.items():
            vs = x if type(x) is list else [x]
            check(
                k in p["axes"] and vs and all(type(j) is int and j in p["axes"][k] for j in vs),
                f"domain R{i} {k}",
            )
            guard[k] = sorted(set(vs))
        for k, v in writes.items():
            check(
                k in p["bits"] and type(v) is int and 0 <= v < (1 << p["bits"][k]),
                f"output R{i} {k}",
            )
        normalized.append(dict(id=i, when=guard, set=writes, lines=sorted(set(refs))))
    return normalized


def status(values):
    if len(values) == 0:
        return "open"
    if len(values) == 1:
        return "fixed"
    return "conflict"


def active(r, x):
    return all(x[k] in vs for k, vs in r["when"].items())


def observe(p, rules):
    tab = []
    for x in domain(p):
        by = {f: {} for f in p["bits"]}
        for r in rules:
            if active(r, x):
                for f, v in r["set"].items():
                    by[f].setdefault(v, []).append(r["id"])
        tab.append(
            dict(
                x=x,
                outputs={
                    f: dict(
                        kind=status(b),
                        values=sorted(b),
                        support=[dict(value=v, rules=b[v]) for v in sorted(b)],
                    )
                    for f, b in by.items()
                },
            )
        )
    return tab


def counts(tab):
    return dict(
        Counter(
            "conflict" if "conflict" in kinds else "incomplete" if "open" in kinds else "unique"
            for kinds in ({a["kind"] for a in row["outputs"].values()} for row in tab)
        )
    )


def compare(x, y):
    """x=source-side evidence; y=author's proposed restriction. Never compare ex falso."""
    if "conflict" in (x["kind"], y["kind"]):
        return "conflict"
    if x["values"] == y["values"]:
        return "same"
    if x["kind"] == "open":
        return "stronger"
    if y["kind"] == "open":
        return "weaker"
    return "opposite"


def difference(t1, t2):
    diff = []
    for a, b in zip(t1, t2, strict=True):
        check(a["x"] == b["x"] and a["outputs"].keys() == b["outputs"].keys(), "profile changed")
        for f, x in a["outputs"].items():
            y = b["outputs"][f]
            if x["values"] != y["values"]:
                diff.append(
                    dict(
                        x=a["x"],
                        field=f,
                        relation=compare(x, y),
                        before=x["values"],
                        after=y["values"],
                    )
                )
    return diff


def review(p, rules, evidence):
    """Eliminate the whole proposal. Test its implications using the independent clauses only.
    Any conflicting evidence in the row makes the entire input unavailable as a witness.
    """
    reviewed = []
    for r in rules:
        for f, val in r["set"].items():
            usable = 0
            bad = []
            conflict = 0
            for row in evidence:
                if not active(r, row["x"]):
                    continue
                if any(o["kind"] == "conflict" for o in row["outputs"].values()):
                    conflict += 1
                    continue
                usable += 1
                b = row["outputs"][f]
                if b["values"] != [val]:
                    alt = b["values"][0] if b["values"] else int(val == 0)
                    bad.append(
                        dict(
                            x=row["x"],
                            alternative=alt,
                            why="unconstrained" if not b["values"] else "opposite",
                        )
                    )
            state = (
                "counterexample"
                if bad
                else "blocked"
                if not usable
                else "partial"
                if conflict
                else "supported"
            )
            reviewed.append(
                dict(
                    rule=r["id"],
                    field=f,
                    value=val,
                    state=state,
                    usable=usable,
                    conflicting=conflict,
                    violations=len(bad),
                    witness=bad[0] if bad else None,
                )
            )
    return reviewed
