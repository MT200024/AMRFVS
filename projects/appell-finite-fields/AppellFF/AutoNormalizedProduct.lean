import AppellFF.AutoNormalizedCoeff

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.normalized_binom_product {F : Type*} [Field F] [Fintype F] (θ : AddChar F ℂ) (hp : θ.IsPrimitive) (ht : θ ≠ 1) (n : ℕ) (A₀ : Character F) (A B : Fin n → Character F) (h₀ : A₀ ≠ 1) (h : ∀ i, A i ≠ B i) (χ : Character F) : (∏ i : Fin n, binom (A i * χ) (B i * χ) / binom (A i) (B i)) = χ (-1)^n * (∏ i : Fin n, g θ (A i * χ) / g θ (A i) * (g θ (B i * χ)⁻¹ / g θ (B i)⁻¹)) := by
  classical
  simp_rw [normalized_shifted_binom θ hp ht _ _ χ (h _)]
  simp_rw [mul_assoc]
  rw [Finset.prod_mul_distrib]
  simp
