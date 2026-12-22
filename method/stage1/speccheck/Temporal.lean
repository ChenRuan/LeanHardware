/- Executable finite obligations. No simulator, clock semantics or source code
   is trusted to Lean here. Input alignment is part of the data boundary. -/
import Std

namespace SpecCheck.Temporal

-- Designer / draft / revision. None is unknown, never a matching answer.
abbrev Point := Option Nat × Option Nat × Option Nat

def goodBefore (p : Point) : Bool := p.1.isSome && p.2.1 == p.1
def goodAfter (p : Point) : Bool := p.1.isSome && p.2.2 == p.1

def improve (xs : List Point) : Bool :=
  xs.all (fun p => !goodBefore p || goodAfter p) &&
  xs.any (fun p => !goodBefore p && goodAfter p)

/-- An accepted edit preserves every observed agreement and fixes at least one
    discrepancy. There is no statement about unsampled cycles. -/
theorem improves_iff (xs : List Point) :
    improve xs = true ↔
      (∀ p ∈ xs, goodBefore p = true → goodAfter p = true) ∧
      (∃ p ∈ xs, goodBefore p = false ∧ goodAfter p = true) := by
  simp [improve]
  grind

theorem unknown_never_counts (a b : Option Nat) :
    goodBefore (none, a, b) = false ∧ goodAfter (none, a, b) = false := by
  simp [goodBefore, goodAfter]

/-- An endpoint that agrees cannot rule out a concrete, earlier mismatch.
    Both draft observations must be known. -/
def hidden (early last : Point) : Bool :=
  early.1.isSome && early.2.1.isSome && !goodBefore early && goodBefore last

theorem hidden_iff (early last : Point) :
    hidden early last = true ↔
      early.1 ≠ none ∧ early.2.1 ≠ none ∧ early.1 ≠ early.2.1 ∧
      last.1 ≠ none ∧ last.1 = last.2.1 := by
  simp [hidden, goodBefore, Option.isSome_iff_ne_none]
  grind

end SpecCheck.Temporal
