import AppellFF.AutoBinomLower
import AppellFF.AutoBinomDiagonal

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.binom_diag_eq_lower {F : Type*} [Field F] [Fintype F] (A : Character F) (hA : A ≠ 1) : binom A A = binom A 1 := by
  rw [binom_nontrivial_diagonal A hA, binom_trivial_lower A hA]
