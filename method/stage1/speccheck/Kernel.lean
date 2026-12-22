/- SpecCheck: finite, conjunctive, partial assignments to unsigned fields.
   All signal identifiers are lowered to numeric indices by the front end.
   No model-produced source fragments are elaborated. -/
import Std
set_option maxRecDepth 4096
set_option maxHeartbeats 4000000
namespace SpecCheck

inductive Cell where
  | free
  | fixed (n : Nat)
  | clash
  deriving DecidableEq, Repr

def add (n : Nat) : Cell → Cell
  | .free => .fixed n
  | .fixed k => if n = k then .fixed n else .clash
  | .clash => .clash

def summarize : List Nat → Cell
  | [] => .free
  | n :: ns => add n (summarize ns)

def permits : Cell → Nat → Prop
  | .free, _ => True
  | .fixed k, v => k = v
  | .clash, _ => False

theorem add_iff (n : Nat) (s : Cell) (v : Nat) :
    permits (add n s) v ↔ n = v ∧ permits s v := by
  cases s with
  | free => simp [add, permits]
  | fixed k =>
    by_cases h : n = k
    · simp [add, permits, h]
    · simp [add, permits, h]
      grind
  | clash => simp [add, permits]

/-- The classification is exact, not a precedence order imposed on rules. -/
theorem summary_iff (writes : List Nat) (v : Nat) :
    permits (summarize writes) v ↔ ∀ k ∈ writes, k = v := by
  induction writes with
  | nil => simp [summarize, permits]
  | cons n ns ih => simp [summarize, add_iff, ih]

theorem no_solution (ws : List Nat) (h : summarize ws = .clash) :
    ¬ ∃ v, ∀ k ∈ ws, k = v := by
  rintro ⟨v, hv⟩
  have hc := (summary_iff ws v).mpr hv
  simp [h, permits] at hc

theorem singleton (ws : List Nat) (k : Nat) (h : summarize ws = .fixed k) (v : Nat) :
    (∀ j ∈ ws, j = v) ↔ k = v := by
  rw [← summary_iff, h]
  rfl

/-- Output fields have at least one bit. 0 and 1 are distinct legal witnesses. -/
theorem two_choices (ws : List Nat) (h : summarize ws = .free) :
    (∀ j ∈ ws, j = 0) ∧ (∀ j ∈ ws, j = 1) := by
  simp [← summary_iff, h, permits]

abbrev Input := List Nat
abbrev Guard := List (Nat × List Nat)
abbrev Rule := Guard × List (Nat × Nat)

def matchesAll (x : Input) (g : Guard) : Bool :=
  g.all fun (i, vs) => (x[i]?).any fun n => vs.contains n

def writes (x : Input) (rs : List Rule) (j : Nat) : List Nat :=
  rs.flatMap fun (g, fields) =>
    if matchesAll x g then fields.filterMap fun (i,v) =>
      if i == j then some v else none
    else []

def inputs : List (List Nat) → List Input
  | [] => [[]]
  | vs :: vs' => vs.flatMap fun n => (inputs vs').map (n :: ·)

-- 0 is free, 1 is impossible, n+2 is the unique required value n.
def encode : Cell → Nat
  | .free => 0
  | .clash => 1
  | .fixed k => k+2

def row (rs : List Rule) (m : Nat) (x : Input) : List Nat :=
  (List.range m).map fun j => encode (summarize (writes x rs j))

def grid (axes : List (List Nat)) (rs : List Rule) (m : Nat) : List (List Nat) :=
  (inputs axes).map (row rs m)

/-- A countermodel must meet *every* independent obligation on every field;
    the author's extra requirement is never an assumption here. -/
def legal (widths : List Nat) (rs : List Rule) (x ys : List Nat) : Bool :=
  ys.length == widths.length &&
  (List.range widths.length).all fun i =>
    let v := ys[i]?.getD 0
    decide (v < 2 ^ (widths[i]?.getD 0)) && (writes x rs i).all (· == v)

def refutes (axes : List (List Nat)) (widths : List Nat)
    (evidence : List Rule) (proposed : Rule) (x ys : List Nat) : Bool :=
  (inputs axes).contains x && matchesAll x proposed.1 &&
  legal widths evidence x ys &&
  proposed.2.any fun (i, k) => (ys[i]?).any (· != k)

#print axioms summary_iff
#print axioms no_solution
#print axioms singleton
#print axioms two_choices
end SpecCheck
