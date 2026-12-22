import Std

namespace Sampling
-- Reset is active if asserted=true. Each step here has one clock rise;
-- reset is driven before and held through that rise, with no hidden pulse.
variable {Q I : Type}

def before (async asserted : Bool) (zero q : Q) : Q :=
  if async && asserted then zero else q

def after (async : Bool) (zero : Q) (step : Q → I → Q)
    (q : Q) (x : Bool × I) : Q :=
  if x.1 then zero else step (before async x.1 zero q) x.2

def run (async : Bool) (zero : Q) (step : Q → I → Q) (q : Q) :
    List (Bool × I) → List Q
  | [] => []
  | x :: xs =>
    let next := after async zero step q x
    next :: run async zero step next xs

theorem edgeOnly (zero : Q) (step : Q → I → Q) (q : Q) (xs : List (Bool × I)) :
    run true zero step q xs = run false zero step q xs := by
  induction xs generalizing q with
  | nil => rfl
  | cons x xs ih =>
    obtain ⟨rst, i⟩ := x
    cases rst <;> simp [run, after, before, ih]

theorem separated (zero q : Q) (h : zero ≠ q) :
    before true true zero q ≠ before false true zero q := h

end Sampling

#print axioms Sampling.edgeOnly
#print axioms Sampling.separated
