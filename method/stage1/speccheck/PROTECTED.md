# When the designer disagrees with an approved requirement

A passing test or a designer response must not silently supersede an approved
requirement. This optional step is deliberately separate from the unguarded
[temporal review](TEMPORAL.md). Both the RTL draft and the reference can make
the same mistake.

**Before querying a designer:** record the agreed source, sampling protocol,
input histories and the outputs that must hold. A reviewer can derive these
points from a general invariant, without access to the implementation. Store
the resulting plan independently of any model response. Pin its digest in a
trusted ledger. Do not derive protected values from the designer's outputs.

**After querying:** check each protected point against the designer. Keep
contradictions separate from missing answers. A disagreement blocks automatic
handoff to the spec editor; it is not evidence of which side is correct.
A revision must pass these points *and* improve the previous observations
without losing an agreement. A human can supersede a stale requirement by
approving a new plan and rerunning the review, not by silently dropping a point.

## Try it

Run this Python snippet in a clean scratch directory with the repository on
the module path, or from the repository root. It creates one new Lean file.
Here a reference allows an unrequested transfer. Copying that behavior fixes
the sole measured difference, but violates the approved rule.

```python
from method.stage1.speccheck import protected

brief = "A grant requires a request."
protocol = "Reset first. Drive req before the rise. Integers are unsigned."
drives = {"idle": [{"req": 0}]}
plan = {
    **protected.binding(brief, protocol, drives),
    "rules": [dict(lines=[1], history="idle", cycle=1, phase="rise",
                   pin="grant", value=0)]
}
samples = [
    dict(cycle=1, phase=phase, designer={"grant": int(phase == "rise")},
         draft={"grant": 0}, revision={"grant": int(phase == "rise")})
    for phase in ("before", "rise", "fall")
]
data = {"widths": {"grant": 1},
        "histories": [dict(id="idle", endpoint="rise", samples=samples)]}

audit, prompt = protected.guarded_editor_prompt(
    brief, protocol, "", data, drives, plan
)
assert prompt is None and audit["conflicts"][0]["observed"] == 1
audit, source = protected.assess(brief, protocol, data, drives, plan)
assert audit["temporal"]["improves_observations"]
assert not audit["allow_revision"]
with open("Guard.lean", "x", encoding="utf-8", newline="\n") as f:
    f.write(source)
```

Run `lean -j1 Guard.lean` with Lean 4.29. Successful checking certifies the
decision, **including a decision to block**. Read `allow_revision`; a zero
Lean exit code alone is not an acceptance. The adapter does not run Lean.

## Contract and limits

- A plan cites nonblank, one-based lines of the exact brief; the binding
  includes the protocol and drives. Supply one value per protected
  history, cycle, phase and output. A point outside the sampled records,
  an empty rule set, a changed source or inconsistent widths fails closed.
- `conflicts` are known disagreements. `unanswered` contains unknown designer
  values. Either blocks automatic use of the answers. Without a revision the
  editor can be consulted, but no revision can be authorized. Keep the plan,
  recorded data, and receipts together. Hashes are not signatures.
- `adopt_iff` checks the generic boolean decision. `answers_ok` and
  `adoption_ok` check the actual finite triples. The kernel does not certify
  source interpretation, the correspondence of traces and pin labels, or
  that the cited text entails the rule. A post-hoc requirement is a
  diagnostic, not independent validation. This is not a complete RTL proof.
