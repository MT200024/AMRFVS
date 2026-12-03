import AppellFF.AutoGreeneTop
import AppellFF.CharacterSums

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.shifted_binom_top_rescale {F : Type*} [Field F] [Fintype F] (θ : AddChar F ℂ) (hθ : θ.IsPrimitive) (A χ : Character F) (hA : A ≠ 1) : q F * binom (A * χ) χ = χ (-1) * (g θ (A * χ) * g θ χ⁻¹ / g θ A) := by
  rw [shifted_binom_top θ hθ A χ hA]
  have hq : q F ≠ 0 := q_ne_zero
  field_simp [hq] <;> ring
