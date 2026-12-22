"""Offline front end. Field values must be unsigned constants; rules are conjunctive."""

from collections import Counter, defaultdict

from .spec_ir import check, counts, difference, observe, parse, review, sha


def summary(tab):
    return {k: counts(tab).get(k, 0) for k in ("unique", "incomplete", "conflict")}


def extract(profile, text, obj):
    rules = parse(profile, text, obj)
    table = observe(profile, rules)
    return dict(rules=rules, notes=obj["notes"], counts=summary(table), table=table)


def citations(rules, cell):
    return sorted(
        {n for v in cell["support"] for rid in v["rules"] for n in rules[rid - 1]["lines"]}
    )


def rank(x):
    return (sum(bool(i) for i in x.values()), tuple(x.values()))


def obligations(p, rules, evidence):
    """Use a total in-range vector for each counterexample. Other outputs keep their obligations."""
    checked = review(p, rules, evidence)
    for item in checked:
        w = item["witness"]
        if not w:
            continue
        row = next(t for t in evidence if t["x"] == w["x"])
        ys = {k: (c["values"] or [0])[0] for k, c in row["outputs"].items()}
        ys[item["field"]] = w["alternative"]
        check(
            all(
                0 <= y < 1 << p["bits"][k] and all(v == y for v in row["outputs"][k]["values"])
                for k, y in ys.items()
            ),
            "bad witness",
        )
        w["output"] = ys
    return checked


def compare_readings(p, author, evidence):
    """Do not count 'both readings conflicted' as agreement or a countermodel."""
    at, et = author["table"], evidence["table"]
    forward = obligations(p, author["rules"], et)
    reverse = obligations(p, evidence["rules"], at)
    return dict(
        forward=forward,
        reverse=reverse,
        differences=difference(et, at),
        forward_counts=dict(Counter(c["state"] for c in forward)),
        reverse_counts=dict(Counter(c["state"] for c in reverse)),
    )


def questions(doc, author, evidence=None):
    """One concrete witness per field and outcome pair. Row counts can overlap.
    Do not treat a field without an assignment in a contradictory row as a free output."""
    idx = defaultdict(list)
    for i, ar in enumerate(author["table"]):
        er = evidence["table"][i] if evidence else None
        a = ar["outputs"]
        b = er["outputs"] if er else {}
        ac = any(s["kind"] == "conflict" for s in a.values())
        bc = any(s["kind"] == "conflict" for s in b.values())
        for f, av in a.items():
            ev = b.get(f)
            if av["kind"] == "conflict":
                kind = "author_conflict"
            elif ev and ev["kind"] == "conflict":
                kind = "evidence_conflict"
            elif ac or bc:
                continue
            elif ev and ev["values"] != av["values"]:
                if not ev["values"]:
                    kind = "added"
                elif not av["values"]:
                    kind = "omitted"
                else:
                    kind = "disagree"
            elif not av["values"]:
                kind = "open"
            else:
                continue
            group = (kind, f, tuple(av["values"]), tuple(ev["values"]) if ev else None)
            idx[group].append((i, ar["x"], av, ev))
    lines = doc.splitlines()
    result = []
    for (kind, f, av, ev), entries in idx.items():
        i, x, acell, ecell = min(entries, key=lambda t: rank(t[1]))
        al = citations(author["rules"], acell)
        el = citations(evidence["rules"], ecell) if ecell else []
        # Raw citations indicate a trace, never semantic endorsement of the rule.
        if kind == "open":
            q = f"Is {f} required to have a particular value here, or is it an implementation choice?"
        elif kind in ("evidence_conflict", "author_conflict"):
            q = f"Overlapping clauses disagree on {f}. Is there a priority, or is this input excluded?"
        elif kind == "added":
            q = f"The proposed reading requires {f}={av[0]}; the independent reading does not. What requires this value here?"
        elif kind == "omitted":
            q = f"The independent reading requires {f}={ev[0]}; should the proposed reading require it too?"
        else:
            q = f"The readings disagree on {f}. Which value and exceptions apply?"
        row = author["table"][i]["outputs"]
        choices = None
        if kind == "open":
            y = {k: (c["values"] or [0])[0] for k, c in row.items()}
            choices = [y, dict(y, **{f: 1})]
        result.append(
            dict(
                kind=kind,
                field=f,
                input=x,
                rows=len(entries),
                proposal=list(av),
                evidence=list(ev) if ev is not None else None,
                proposal_lines=al,
                evidence_lines=el,
                source=[dict(line=n, text=lines[n - 1]) for n in sorted(set(al + el))],
                alternatives=choices,
                question=q,
                decision=None,
            )
        )
    return sorted(result, key=lambda q: (rank(q["input"]), q["field"], q["kind"]))


def analyze(profile, doc, proposal, reading=None):
    a = extract(profile, doc, proposal)
    b = extract(profile, doc, reading) if reading is not None else None
    qs = questions(doc, a, b)
    return dict(
        profile=profile,
        document_sha256=sha(doc),
        proposal=a,
        evidence=b,
        review=compare_readings(profile, a, b) if b else None,
        questions=qs,
        verdict="review" if qs else ("no_issue_in_slice" if b else "missing_second_reading"),
    )


def intervention(before, after):
    check(before["profile"] == after["profile"], "profile mismatch")
    axes = list(before["profile"]["axes"])

    def key(row):
        return tuple(row["x"][k] for k in axes)

    new = {key(row): row for row in after["proposal"]["table"]}
    old = before["proposal"]["table"]
    changes = difference(old, [new[key(row)] for row in old])
    return dict(
        changed_fields=len(changes),
        changed_inputs=len({tuple(c["x"].items()) for c in changes}),
        changed_prior_values=sum(len(c["before"]) == 1 for c in changes),
        changes=changes,
    )
