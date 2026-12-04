import AppellFF.AutoNormalizedProduct
import AppellFF.AutoGreeneTopRescale

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.greene_mccarthy_general {F : Type*} [Field F] [Fintype F] [Fintype (Character F)] (θ : AddChar F ℂ) (hp : θ.IsPrimitive) (ht : θ ≠ 1) (n : ℕ) (A₀ : Character F) (A B : Fin n → Character F) (h₀ : A₀ ≠ 1) (h : ∀ i, A i ≠ B i) (x : F) : (∏ i : Fin n, (binom (A i) (B i))⁻¹) * (q F / (q F - 1) * ∑ χ : Character F, binom (A₀ * χ) χ * (∏ i : Fin n, binom (A i * χ) (B i * χ)) * χ x) = (1 / (q F - 1)) * ∑ χ : Character F, (g θ (A₀ * χ) / g θ A₀) * (∏ i : Fin n, g θ (A i * χ) / g θ (A i) * (g θ (B i * χ)⁻¹ / g θ (B i)⁻¹)) * g θ χ⁻¹ * χ (-1)^(n+1) * χ x := by
  classical
  rw [← mul_assoc, Finset.mul_sum, Finset.mul_sum]
  apply Finset.sum_congr rfl
  intro χ _
  have hp' : (∏ i : Fin n, (binom (A i) (B i))⁻¹) * (∏ i : Fin n, binom (A i * χ) (B i * χ)) = (∏ i : Fin n, binom (A i * χ) (B i * χ) / binom (A i) (B i)) := by
    rw [← Finset.prod_mul_distrib]
    apply Finset.prod_congr rfl
    intro i hi
    ring
  have hh := normalized_binom_product θ hp ht n A₀ A B h₀ h χ
  have htop := shifted_binom_top_rescale θ hp A₀ χ h₀
  calc
    _ = (1 / (q F - 1)) * (q F * binom (A₀ * χ) χ) * ((∏ i : Fin n, (binom (A i) (B i))⁻¹) * (∏ i : Fin n, binom (A i * χ) (B i * χ))) * χ x := by ring
    _ = _ := by rw [htop, hp', hh, pow_succ] <;> ring
