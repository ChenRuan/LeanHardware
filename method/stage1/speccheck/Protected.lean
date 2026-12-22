import Std

/- A guard holds (required value, designer value, proposed value).
   A missing answer is never confirmation. -/
namespace SpecCheck.Protected

abbrev Guard := Option Nat × Option Nat × Option Nat

def answered (p : Guard) : Bool := p.1.isSome && p.2.1 == p.1
def respected (p : Guard) : Bool := p.1.isSome && p.2.2 == p.1

def consistent (rules : List Guard) : Bool :=
  !rules.isEmpty && rules.all answered

def adopt (improved : Bool) (rules : List Guard) : Bool :=
  improved && consistent rules && rules.all respected

theorem adopt_iff (improved : Bool) (rules : List Guard) :
    adopt improved rules = true ↔
      improved = true ∧ rules ≠ [] ∧
      ∀ p ∈ rules, answered p = true ∧ respected p = true := by
  simp [adopt, consistent]
  grind

end SpecCheck.Protected
