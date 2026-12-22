# SpecCheck: a read-only review alongside LeanSpec

Already have a draft, or need to revisit an earlier timing decision?
See [temporal feedback](TEMPORAL.md) for an optional, independent observation
channel with an end-to-end example, prompt separation and finite Lean checks.
It does not change the default LeanHardware pipeline.
For hard requirements, [check the designer's answer](PROTECTED.md) before
letting a new observation override a previous decision.

Check a **translation** before relying on a proof about the translation.
The two commands below are optional. They do not modify the LeanSpec pipeline,
feed the designer, load generated Lean from a case, call a model, or read RTL.
Use Python 3.10+ from the repository root. No pip dependencies.

## 1. Replay the included review

```sh
python -B -m method.stage1.speccheck method/stage1/speccheck/example --edit change --out review
python -B -m unittest discover -s method/stage1/speccheck -t . -q
```

The two short readings are hand-written test fixtures. The brief requires
grant when enabled **and** requested. For `enabled=1, request=0`, the first
reading requires grant while the second leaves it open. The review finds one
`added` question and a countermodel, not a design bug. The example deliberately
reuses that same faulty first reading after changing a condition, producing
`intervention_inert`.

* `review/questions.json`: trigger, disputed output, source lines, alternatives
  where applicable and edit signals. A question is not a decision.
* `review/report.json`: both input grids, obligations and concrete witnesses.
* `review/Audit.lean` and `index.json`: closed grid checks and witnesses indexed
  back to the review. Only validated numbers enter the generated code.

To check those statements use `lean -j1 review/Audit.lean` with the repository
toolchain (Lean 4.29.0, Std only). Alternatively pass `--lean` with a new output
directory and a matching default `lean` on PATH. This also checks the theorem
list and reported axioms. Neither can prove that the readings capture the
natural-language intent. A contradictory row cannot serve as a countermodel.
The two readers can also agree on the same mistake.

## 2. Inspect an existing Stage 1 run

Set `ROUND` to a case's `steps/round1` directory. This is a separate check,
not a required step or a new success criterion. It works without the two
readings above.

```sh
python -B -m method.stage1.speccheck.stage1 "$ROUND/02_formalization.json" --out early.json
python -B -m method.stage1.speccheck.stage1 "$ROUND/04_properties.json" --out later.json
```

The early check uses only the input, extracted clauses, expressible properties
and sampling configuration in step 02. The second command is an optional
retrospective check using the actual property results. Neither reads later
steps or live case state. Use unmodified, successful, sealed round-one files.
The loader checks envelope consistency, the upstream source digest and exact
clause spans; it does not authenticate a run or replace LeanSpec's chain audit.

A property citing a clause containing the word *asynchronous* while a clocked
probe samples only *after_edge* gets a `phase_review` cue. Inspect the cited
lines and statement: mentioning reset in the same clause does not necessarily
make an unrelated property asynchronous. This lexical screen can also miss
other phrasings. No cue is not proof of coverage.

For an independent control, the following two small models differ *only* in
reset timing. With reset asserted between edges and held through the next
edge, all 14 post-edge observations coincide. Sampling once before the next
edge distinguishes `0000` from `1111`. The Lean example proves equality of all
post-edge observations in the stated abstract model, and separation before
the edge from a nonzero state. It does not prove Verilog equivalence.

```sh
lean -j1 method/stage1/speccheck/example/Observation.lean
iverilog -g2012 -s bench -o reset.vvp method/stage1/speccheck/example/reset_pair.sv
vvp reset.vvp
```

## New inputs

Prepare a directory as in `example/`. Use a fresh output path for each run.

1. Provide `spec.txt` (UTF-8) and `profile.json`. The profile declares the
   finite input axes, unsigned output widths, and the observation frame.
   The frame is a human-defined scope, not a parser for arbitrary time logic.
2. Run the first command with `--prompts` instead of `--edit change` to emit
   two prompts. Have independent readers answer without seeing each other's
   interpretation. Put `author.json` and `reader.json` next to `spec.txt`.
   The author extracts requirements, the reader transcribes literal evidence.
3. Each rule has `when`, `set` and nonempty 1-based `lines`. Conditions
   combine by conjunction. Each input value is an integer or a nonempty list
   of allowed integers. An unspecified output stays open; overlapping
   assignments apply together, not in source order. No hidden priority.
4. Optionally put edited texts, profiles and separate author readings in
   `restyle/`, `remove/` or `change/`. Add one `--edit NAME` per variation.
   A `scope.json` such as `{"field":"grant","when":{"enabled":1}}` records
   where changes are allowed; it is not included in the prompts.
   Redundant requirements can legitimately survive a deletion.
5. To link questions back to native clauses, add `--stage1 FILE` (round-one
   step 01, 02 or 04) to the first command. The source text must match.
   `links.json` uses line overlap only as a navigation aid.

The finite checker accepts at most 512 input points, 12 axes of at most 128
unsigned values each, 12 outputs of 1-64 bits and 256 rules per reading.
It checks only the supplied slice. A successful run exits 0; `--strict` exits
2 on a review cue. Processing errors exit 1. Do not treat a failed run or
missing receipt as a pass. The included fixtures are independent of any
benchmark, reference implementation, hidden test or model session.
