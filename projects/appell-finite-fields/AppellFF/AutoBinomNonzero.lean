import AppellFF.AutoGreeneCoeff
import AppellFF.AutoCharNonzero
import AppellFF.CharacterSums

open scoped BigOperators
open AppellFF
noncomputable section

theorem AppellFF.binom_nonzero_of_ne {F : Type*} [Field F] [Fintype F] (θ : AddChar F ℂ) (hp : θ.IsPrimitive) (ht : θ ≠ 1) (A B : Character F) (h : A * B⁻¹ ≠ 1) : binom A B ≠ 0 := by
  rw [binom_gauss_nontrivial θ hp A B h]
  exact mul_ne_zero (div_ne_zero (character_minus_one_nonzero B) q_ne_zero) (div_ne_zero (mul_ne_zero (gauss_nonzero θ hp ht A) (gauss_nonzero θ hp ht B⁻¹)) (gauss_nonzero θ hp ht (A * B⁻¹)))
