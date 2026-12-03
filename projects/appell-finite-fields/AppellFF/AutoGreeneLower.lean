import AppellFF.AutoGreeneCoeff

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.shifted_binom_pair {F : Type*} [Field F] [Fintype F] (θ : AddChar F ℂ) (hθ : θ.IsPrimitive) (B C χ : Character F) (h : B * C⁻¹ ≠ 1) : binom (B * χ) (C * χ) = (C * χ) (-1) / q F * (g θ (B * χ) * g θ (C * χ)⁻¹ / g θ (B * C⁻¹)) := by
  have he : (B * χ) * (C * χ)⁻¹ = B * C⁻¹ := by group
  have hn : (B * χ) * (C * χ)⁻¹ ≠ 1 := by simpa only [he] using h
  rw [binom_gauss_nontrivial θ hθ (B * χ) (C * χ) hn, he]
