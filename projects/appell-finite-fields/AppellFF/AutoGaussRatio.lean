import AppellFF.JacobiComplete
import AppellFF.CharacterSums

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.gauss_ratio_self {F : Type*} [Field F] [Fintype F] (θ : AddChar F ℂ) (hθ : θ.IsPrimitive) (hθ' : θ ≠ 1) (A : Character F) : g θ A / g θ A = 1 := by
  exact div_self (gauss_nonzero θ hθ hθ' A)
