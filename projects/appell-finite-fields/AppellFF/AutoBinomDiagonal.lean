import AppellFF.JacobiComplete
import AppellFF.CharacterSums

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.binom_nontrivial_diagonal {F : Type*} [Field F] [Fintype F] (A : Character F) (hA : A ≠ 1) : binom A A = -(q F)⁻¹ := by
  unfold binom
  rw [jacobi_inverse A hA]
  calc
    A (-1) / q F * (-A (-1)) = -(q F)⁻¹ * (A (-1) * A (-1)) := by ring
    _ = -(q F)⁻¹ := by rw [character_neg_one_sq, mul_one]
