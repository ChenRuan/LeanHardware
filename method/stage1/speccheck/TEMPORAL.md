# Reopen a timing assumption after a draft exists

LeanSpec already reasons about traces and can present distinguishing waveforms.
The additional check here starts from a different source of evidence:
**what if the current readings all miss the intended behavior?** Use independent
pin histories, compare a draft with confirmed observations, and send a discrepancy
back to the specification reviewer. Do not treat an unanswered question as a rule.

This opt-in adapter is outside the default pipeline. It does not launch an agent,
run untrusted designs, load a benchmark, or silently edit an approved spec.
If an observation could contradict an approved requirement, use the
[protected review](PROTECTED.md) before handing the observation to the editor.

## Replay the finite check

From the repository root (Python 3.10+, Lean 4.29 for certificate checking):

```sh
python -B -m method.stage1.speccheck.temporal method/stage1/speccheck/example/temporal.json --out review-timing
lean review-timing/Review.lean
python -B -m unittest discover -s method/stage1/speccheck -t . -q
```

The output directory must be new. In this synthetic example both versions
agree with the designer on the last cycle. A pulse is one cycle late in the
draft. The first disagreement is at cycle 2, the revision fixes two samples
and loses none. `report.json` includes the source and certificate digests.
Writing `Review.lean` is **not** checking it; run Lean and require success.

## Connect the stages

1. Freeze the public brief, existing decisions, reset protocol, interface, and
   initial RTL. An independent reader sees the brief and interface, not RTL,
   test vectors or expected outputs. Lock its input histories before querying
   a knowledgeable designer. A simulator for a reference circuit is an oracle,
   not an unaided answer inferred from natural language.
2. Align outputs at explicit observation times. Keep the first divergence per
   history and pin, including disagreement before a matching endpoint. A
   missing or unknown designer value cannot be used as a positive match.
3. Give an independent editor the public brief, prior confirmations, inputs
   and **designer observations only**. Ask for a general trigger, sampling
   edge, state update and exceptions. Cite the original requirement and
   identify any rule to supersede. Confirm disputed intent with the owner.
4. Pass only reviewed prose additions to a separate RTL writer. Do not attach
   the new waveforms, reference source, official tests or verdicts. Preserve
   the previous draft and record the revision as a new artifact.
5. Recheck the same observations, including prior confirmed examples. Keep a
   proposed revision only if it fixes at least one known disagreement and
   loses no previous agreement. Replay independent histories and run the
   original tests separately. A remaining failure is not proof of a spec bug.

`timing_flow.py` provides the three pure prompt constructors. The clock
protocol and actual pin drives belong to the caller. For instance:

```python
from method.stage1.speccheck import timing_flow as flow

brief = "Return a one-cycle done pulse after a request."
protocol = "Reset first. Drive request before the rise; use n for repetition.\n"
prior = "Request is accepted on a rising edge."
plan = flow.planning_prompt(brief, protocol)

# Toy traces, no reference implementation or hidden tests.
# In a real experiment use simulator records, not generated expectations.
drives = {"request": [{"request": 1}, {"n": 3}]}
samples = []
for cycle in range(1, 5):
    for phase in ("before", "rise", "fall"):
        edge = cycle - int(phase == "before")
        samples.append(dict(cycle=cycle, phase=phase,
                            designer={"done": int(edge == 2)},
                            draft={"done": int(edge == 3)}))
data = {"widths": {"done": 1},
        "histories": [{"id": "request", "endpoint": "rise", "samples": samples}]}
question = flow.editor_prompt(brief, protocol, prior, data, drives)
assert question is not None

# Here a human has confirmed the rule in place of a live editor and designer.
reviewed_text = "For a request accepted at edge t, assert done at t+1 for one cycle."
draft = "/* replace with the original RTL in a real trial */"
writer = flow.revision_prompt(brief, protocol, prior, draft,
                              clarification=reviewed_text)
control = flow.revision_prompt(brief, protocol, prior, draft)
assert '"observations"' in question and '"observations"' not in writer
```

For a complete runnable prompt round see `test_timing_flow.py`. Plain text
filters are hygiene checks, **not** enforcement against a malicious editor.
Use clean workspaces, appropriate model permissions, and an independent
evaluator. Never splice a model-generated string into executable test code.

## Input and trust boundary

* `widths` maps output IDs to 1..256 bits. Each independent history has
  a unique `id`, an `endpoint` phase on its final sampled cycle, and
  chronological `samples`. Each sample has `cycle` (one-based), `phase`
  (`before`, `rise`, `fall`), `designer`, `draft` and optionally `revision`.
  Every role must assign every output an unsigned bit pattern or JSON null.
  A revision must be present on all samples or none. Use null for unknowns,
  including X/Z. A draft unknown at a known coordinate requires review.
* The editor adapter supports all three phases per sampled cycle with a rise
  endpoint, or fall-only sampling. The general checker also handles sparse
  observations. When cycles are skipped, explicitly list sampled cycles in
  the editor input; no interpolation across missing cycles is assumed.
* `Temporal.lean` proves the strict-improvement predicate and the conditions
  for a hidden disagreement. Generated proofs check the distinct observed
  triples and concrete early/terminal value pairs by kernel reduction.
  Repetition does not change the existential or universal checks. The
  Python front end binds pins, ordering, and time to triples; the kernel
  does not certify that mapping, the simulator, the prose, or untested inputs.
* A bounded solver witness should be independently replayed on the RTL
  before asking about it. If a trace is illegal or if the model is missing
  state, revise the environment or specification rather than hard-coding
  an example into the design.
