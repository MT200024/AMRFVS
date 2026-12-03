import AppellFF.AutoCharNonzero
import AppellFF.CharacterSums

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.character_minus_one_inverse {F : Type*} [Field F] [Fintype F] (A : Character F) : (A (-1))⁻¹ = A (-1) := by
  have h := character_minus_one_nonzero A
  apply (mul_right_cancel₀ h)
  rw [inv_mul_cancel₀ h, character_neg_one_sq A]
