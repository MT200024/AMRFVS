import AppellFF.JacobiComplete
import AppellFF.CharacterSums

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.binom_gauss_nontrivial {F : Type*} [Field F] [Fintype F] (θ : AddChar F ℂ) (hθ : θ.IsPrimitive) (A B : Character F) (h : A * B⁻¹ ≠ 1) : binom A B = B (-1) / q F * (g θ A * g θ B⁻¹ / g θ (A * B⁻¹)) := by
  unfold binom
  rw [jacobi_nontrivial_product θ hθ A B⁻¹ h]
