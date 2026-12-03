import AppellFF.Core

noncomputable section
namespace AppellFF
variable {F : Type*} [Field F] [Fintype F]

theorem gauss_reflection (θ : AddChar F ℂ) (hθ : θ.IsPrimitive)
    (hθ' : θ ≠ 1) (χ : Character F) :
    g θ χ * g θ χ⁻¹ = q F * χ (-1) - (q F - 1) * charDelta χ := by
  classical
  by_cases h : χ = 1
  · subst χ
    have hone : (1 : Character F) (-1) = 1 :=
      MulChar.one_apply (isUnit_iff_ne_zero.mpr (neg_ne_zero.mpr one_ne_zero))
    simp [trivial_gauss θ hθ', charDelta, q, hone] <;> ring
  · have hi : χ⁻¹ ≠ 1 := by simpa using h
    have hh : g θ χ⁻¹ * g θ⁻¹ χ = q F := by
      simpa only [g, q, inv_inv] using
        (gaussSum_mul_gaussSum_eq_card (χ := χ⁻¹) hi hθ)
    have hshift : χ (-1) * g θ⁻¹ χ = g θ χ :=
      mul_gaussSum_inv_eq_gaussSum χ θ
    simp only [charDelta, if_neg h, mul_zero, sub_zero]
    calc
      g θ χ * g θ χ⁻¹ = (χ (-1) * g θ⁻¹ χ) * g θ χ⁻¹ := by rw [hshift]
      _ = χ (-1) * (g θ χ⁻¹ * g θ⁻¹ χ) := by ring
      _ = q F * χ (-1) := by rw [hh]; ring
end AppellFF
