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
    simp [trivial_gauss θ hθ', charDelta, q]
    <;> ring
  · have hi : χ⁻¹ ≠ 1 := by simpa using h
    have hh := gaussSum_mul_gaussSum_eq_card (χ := χ⁻¹) hi hθ
    rw [inv_inv, gaussSum_inv_right] at hh
    have hs : χ (-1) * χ (-1) = 1 := by
      rw [← map_mul]
      simp
    have hh' : g θ χ⁻¹ * (χ (-1) * g θ χ) = q F := hh
    simp only [charDelta, if_neg h, mul_zero, sub_zero]
    calc
      g θ χ * g θ χ⁻¹ = (g θ χ * g θ χ⁻¹) * 1 := by ring
      _ = χ (-1) * (g θ χ⁻¹ * (χ (-1) * g θ χ)) := by rw [← hs]; ring
      _ = q F * χ (-1) := by rw [hh']; ring
end AppellFF
