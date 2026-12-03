import AppellFF.AutoGreeneCoeff

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.shifted_binom_top {F : Type*} [Field F] [Fintype F] (θ : AddChar F ℂ) (hθ : θ.IsPrimitive) (A χ : Character F) (hA : A ≠ 1) : binom (A * χ) χ = χ (-1) / q F * (g θ (A * χ) * g θ χ⁻¹ / g θ A) := by
  have he : (A * χ) * χ⁻¹ = A := by group
  have hn : (A * χ) * χ⁻¹ ≠ 1 := by simpa only [he] using hA
  rw [binom_gauss_nontrivial θ hθ (A * χ) χ hn, he]
